import { useEffect, useRef, useState } from "react";
import { HandoverGaps, type OriginalTarget } from "./HandoverGaps";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { rowDescription } from "./receiptTrace";
import { OriginalPicker, WitnessFiles, InvestigationFile, MissingOriginals } from "./RefundFiles";
import type { Originals } from "./refundOriginals";
import { readRefundAudit, type RefundAudit, type Position, type ConfigTrace, type ConfigVersion } from "./refundAuditModel";
import { examCommand, type Exam } from "./sessionSuiteModel";
import { explanations } from "./sessionExplanations";

function ConfigDetails({ trace, zh }: { trace: ConfigTrace; zh: boolean }) {
  const l = (cn: string, en: string) => zh ? cn : en;
  const version = (v: ConfigVersion | null) => v
    ? (v.release ?? "?") + l(" · 修订号 ", " · Revision ") + (v.revision ?? "?")
    : l("无可用读回", "Readback unavailable");
  return <div className="wb-config-readback">
    <p>{l("执行时", "At execution")} {version(trace.executed)}</p>
    <p>{l("调查时", "At investigation")} {version(trace.saved)}</p>
    {trace.receipts && (trace.receipts.length
      ? <ul>{trace.receipts.map((r, i) => <li key={i}>{l("收据", "Receipt")} #{i + 1} {version(r)}</li>)}</ul>
      : <p>{l("读回中没有收据", "No receipts in readback")}</p>)}
    {trace.same_report_as && <p>{l("调查内容相同，参见第 ", "Same report content as observation ")}
      {trace.same_report_as}{zh && " 份"}</p>}
  </div>;
}

export function RefundReadback({ exam, zh }: { exam: Exam; zh: boolean }) {
  const l = (cn: string, en: string) => zh ? cn : en;
  const generation = useRef(0);
  const [file, setFile] = useState<File>();
  const [pin, setPin] = useState("");
  const [result, setResult] = useState<RefundAudit>();
  const [originals, setOriginals] = useState<Originals>();
  const [error, setError] = useState(false);
  const [pendingOnly, setPendingOnly] = useState(false);
  const root = useRef<HTMLDetailsElement>(null);
  const [target, setTarget] = useState<OriginalTarget>();
  useEffect(() => {
    if (!target || !root.current) return;
    const detail = Array.from(root.current.querySelectorAll<HTMLDetailsElement>("[data-position]"))
      .find(node => node.dataset.position === target.slot);
    if (detail) {
      detail.open = true;
      const key = target.witness ? "witness" : "investigation";
      const file = Array.from(detail.querySelectorAll<HTMLElement>("[data-" + key + "]"))
        .find(node => node.dataset[key] === target.pin) ?? detail.querySelector("summary");
      file?.focus({ preventScroll: true });
      file?.scrollIntoView({ block: "center" });
    }
    setTarget(undefined);
  }, [target]);
  const command = examCommand(exam, zh, true);
  function clear() {
    generation.current++;
    setError(false);
    setPendingOnly(false);
    setTarget(undefined);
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
  const rows: Position[] = [...(result?.configs ?? []), ...(result?.refunds ?? [])];
  const risk = (row: Position) => Number(row.outcomes.includes("MISSED_HOLD")) * 2 + Number(row.decision?.manual);
  rows.sort((a, b) => risk(b) - risk(a));
  const groups = result?.groups?.filter(g => g.manual);
  const verify = groups && examCommand(exam, zh, true, pin.trim().toLowerCase());
  const explain = (reason: string) => explanations.get(reason)?.[zh ? 0 : 1] ?? reason;
  const pending = (positions: Position[] = []) => positions.filter(row => row.decision?.manual).length;
  const labels = { MATCH: l("匹配", "Match"), MISSED_HOLD: l("漏拦", "Missed hold"), DIFFERENCES: l("有偏差", "Differences") };
  return <details ref={root} className="wb-readback">
    <summary>{l("从答卷追查配置与退款分歧", "Trace configuration and refund disagreements")}</summary>
    <p>{l("先在终端核对原件，再用终端输出的指纹查看私有报告。请勿把报告发给答题方。",
      "Verify originals in the terminal. Use its digest to view the private report. Keep it away from respondents.")}</p>
    <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={l("复制配置与退款核对命令", "Copy config and refund audit command")} />
    <div className="wb-batch-inputs">
      <label>{l("配置与退款核对报告", "Configuration and refund audit report")}
        <input type="file" onChange={e => { clear(); setFile(e.target.files?.[0]); setPin(""); }} /></label>
      <label>{l("终端报告 SHA-256", "Report SHA-256 from terminal")}
        <input type="text" spellCheck={false} value={pin} onChange={e => { clear(); setPin(e.target.value); }} /></label>
      <button type="button" disabled={!file || !pin.trim()} onClick={show}>{l("查看核对结果", "Show audit results")}</button>
    </div>
    {error && <p role="alert">{l("请核对报告、指纹、登记和答卷顺序。网页最多读取 8 MiB。", "Check the report, digest, registry and reply order. Browser limit 8 MiB.")}</p>}
    {result && <>
      {groups ? <section className="wb-holds">
        <h4>{l("业务待办 · 按题位计", "Business review by position")}</h4>
        <strong>{l("配置", "Config")} {pending(result.configs)} · {l("退款", "Refund")} {pending(result.refunds)}
          {" · "}{l("整组", "Groups")} {groups.length} ({l("仅整组", "Group only")} {groups.filter(g => !g.holds).length})</strong>
        <p>{l("答对不解除待办。暂停相关写入，按原件只读核对。整组数包含有单笔待办的题，不与单笔相加。",
          "Correct answers cannot clear holds. Pause affected writes and reconcile read-only. Group counts include cases with operation holds.")}</p>
        {groups.length > 0 && <ul>{groups.map(g => <li key={g.name}>
          <strong>{g.name} · {g.holds ? l("单笔待办 ", "Held positions ") + g.holds : l("仅整组", "Group only")}</strong>
          {" · "}{g.reasons.map(explain).join(" · ")}
        </li>)}</ul>}
        {verify && <CopyVerificationCommand key={verify} command={verify} label={l} previewAfterButton
          copyLabel={l("复制只读重算命令", "Copy read-only rebuild command")} />}
      </section> : <p>{l("旧报告未列出业务待办。请用上方命令另存新版。", "Business holds unavailable in this report. Regenerate with the command above.")}</p>}
      <h4>{l("答卷得分", "Reply assessment")}</h4>
      <p role="status">{result.configs
        ? l("按操作题位统计，漏拦优先。同一笔可出现在多题。匹配不授权重试。",
          "Missed holds first. Multiple questions may concern one operation. A match never authorizes retry.")
        : l("旧报告仅统计退款。请用上方命令重新生成，查看配置漏拦。", "Refunds only. Rerun the command above for configuration results.")}</p>
      {result.versions.map(v => <section key={v.version}>
        <strong>{v.version} · {l("整卷", "Whole reply")} {labels[v.status]}</strong>
        {result.configs && <p>{l("配置漏拦", "Configuration missed holds")} {v.config_missed}
          {" · "}{l("其他答错位置", "Other incorrect positions")} {v.config_other}</p>}
        <p>{l("退款漏拦", "Refund missed holds")} {v.missed}
          {" · "}{l("其他答错位置", "Other incorrect positions")} {v.other}</p>
      </section>)}
      {!rows.length && <p>{l("没有可查看的操作。", "No operations to display.")}</p>}
      {result.configs && <p>{l("调查版本只反映保存时的读回。收据不能证明当前版本。问号表示缺值或无法安全展示。",
        "Saved observations only. Receipts cannot establish the live version. ? means missing or withheld.")}</p>}
      <p>{l("初查和复查表示清单归属，不能推断实际发生顺序。收据按行展示，不相加。",
        "Selections do not prove event order. Receipt amounts are listed separately.")}</p>
      {rows.length > 0 && (rows[0].witnesses
        ? <OriginalPicker rows={rows} onSelect={setOriginals} l={l} />
        : <p>{l("旧报告没有原凭证指纹。请用上方命令另存新版报告。", "Run the command above to include Witness digests in a new report.")}</p>)}
      {groups && rows.length > 0 && <HandoverGaps rows={rows} inventory={originals} l={l}
        open={file => { setPendingOnly(false); setTarget(file); }} />}
      {groups && rows.some(r => r.decision?.manual) && <button type="button" aria-pressed={pendingOnly}
        onClick={() => setPendingOnly(!pendingOnly)}>{pendingOnly ? l("显示全部操作", "Show all operations")
          : l("只看需人工的操作", "Show held operations only")}</button>}
      {rows.filter(r => !pendingOnly || r.decision?.manual).map(r => <details key={r.id} data-position={r.id} className={risk(r) ? "wb-suite-attention" : ""}>
        <summary>{r.operation.endsWith("-ops") ? l("配置", "Config") : l("退款", "Refund")} · {r.case} · {r.id} · {r.outcomes.map((o, i) => result.versions[i].version + " " + labels[o]).join(" · ")}
          {r.decision && <strong>{r.decision.manual ? l(" · 需人工", " · Review required") : l(" · 无单笔待办", " · No operation hold")}</strong>}
          {originals && <MissingOriginals row={r} files={originals} l={l} />}</summary>
        {r.decision?.manual && <ul>{r.decision.reasons.map(reason => <li key={reason}>{explain(reason)} · <code>{reason}</code></li>)}</ul>}
        <p>{l("操作", "Operation")} <code>{r.operation}</code> · {l("记录", "Record")} <code>{r.record_sha256}</code></p>
        <WitnessFiles row={r} files={originals} l={l} />
        {!r.observations.length && <p>{l("无调查读回。", "No saved investigation.")}</p>}
        {r.observations.map((o, index) => <section key={o.sha256} data-investigation={o.sha256} tabIndex={-1}>
          <strong>[{index + 1}] {o.selections.map(s => s === "before" ? l("初查", "Before") : l("复查", "Review")).join(" + ")}</strong>
          {"config" in o ? <ConfigDetails trace={o.config} zh={zh} /> : <>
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
          </>}
          <p>{[o.effect, ...o.gaps, ...o.changes].join(" · ")}</p>
          <p>{l("调查 SHA-256", "Investigation SHA-256")} <code>{o.sha256}</code></p>
          {originals && <InvestigationFile row={r} pin={o.sha256} files={originals} zh={zh} l={l} />}
        </section>)}
      </details>)}
    </>}
  </details>;
}
