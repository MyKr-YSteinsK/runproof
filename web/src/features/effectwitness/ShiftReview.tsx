import { useEffect, useRef, useState } from "react";
import { sha, type Label } from "./inquiryTicket";
import { checkedAdvice, checkedGrade, pinned, readText, request, reviewExample, type Advice, type Grade, type Shift } from "./shiftFiles";
import { ShiftFollow } from "./ShiftFollow";
import { followTarget } from "./followModel";
import { download } from "./ShiftEvidence";
import { shiftError, term } from "./shiftWords";

export function ShiftReview({ data, l, inspect }: { data: Shift; l: Label; inspect: (name: string, finding?: string) => void }) {
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [grade, setGrade] = useState<Grade | null>(null);
  const [sheetPin, setSheetPin] = useState("");
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => { active.current?.abort(); active.current = null; }, []);

  async function check(file?: File) {
    active.current?.abort();
    const task = active.current = new AbortController();
    const timeout = window.setTimeout(() => task.abort(), 10000);
    setReading(true);
    setError("");
    setGrade(null);
    try {
      if (file) {
        const reply = await readText(file, 96 * 1024);
        const body = { op: "shift_grade", ...pinned(data), reply, reply_pin: await sha(reply) };
        const result = await checkedGrade(body, await request(body, task.signal));
        if (active.current === task) setGrade(result);
      } else {
        const body = { op: "shift_review", ...pinned(data) };
        const result = await checkedAdvice(body, await request(body, task.signal));
        const pin = await sha(result.worksheet);
        if (active.current === task) { setAdvice(result); setSheetPin(pin); }
      }
    } catch (err) {
      if (active.current === task) setError(shiftError(err, l));
    } finally {
      window.clearTimeout(timeout);
      if (active.current === task) setReading(false);
    }
  }

  return <details className="sh-transfer sh-review" open={data.pin === reviewExample}>
    <summary>{l("复查回滚建议与证据引用", "Check rollback advice and citations")}</summary>
    {data.pin === reviewExample && <p>{l("10 笔合成请求里有两笔回执都差了 1 分钱。先找回滚，再试两种补查。只有一份工单时，哪种会漏掉差额？",
      "Two of the ten requests have receipts off by a cent. Flag rollbacks, then compare both follow-ups. Which one misses the discrepancy in a single ticket?")}</p>}
    <p>{l("用本地规则另查一次。先读事务状态，只对出现回滚的请求再找回执。其余情况不下结论。", "A separate local rule reads transaction states, then looks for receipts only if a rollback was found. It abstains elsewhere.")}</p>
    {!advice && <button type="button" disabled={reading} onClick={() => void check()} data-action="audit">
      {l("找出有回执的回滚记录", "Find rollbacks with receipts")}</button>}
    {reading && <p role="status">{l("正在核对引用…", "Checking citations…")}</p>}
    {advice && <>
      <p><strong>{l("引用与疑点全部相符", "Fully supported flags")} {advice.audit.matched_flags}
        {" · "}{l("仍有遗漏", "Partial flags")} {advice.audit.partial_flags}
        {" · "}{l("未给意见", "Abstained")} {advice.audit.abstentions}</strong></p>
      <div className="sh-audit-list">{advice.audit.rows.filter(r => r.suggestion).map(row =>
        <button key={row.case} type="button" onClick={() => inspect(row.case, followTarget(data, row.check!).code)}>
          <b>{row.case}</b> · {row.check?.matched ? l("依据齐全", "Supported") : l("依据不足", "Partial")}
          <code>{row.suggestion?.citations.join(" · ")}</code>
          {row.check?.errors.filter(e => e.startsWith("UNSUPPORTED_")).map(e => <span key={e}>{term(e, l)}</span>)}
          {!!row.check?.missed?.length && <span>{l("还需查", "Also check")} · {row.check.missed.map(c => term(c, l)).join(" / ")}</span>}
          {!!row.check?.uncited?.length && <code>{l("未引用", "Uncited")} · {row.check.uncited.join(" · ")}</code>}
        </button>)}</div>
      <ShiftFollow advice={advice} data={data} l={l} inspect={inspect} />
      <h4>{l("交给另一位核对人或 Agent", "Independent reviewer or Agent")}</h4>
      <p>{l("核对表把请求号、对象和回执号换成批内代号，保留合成金额、版本和原建议。按模板逐笔填写结论、疑点和对应位置，再选填好的答卷。核对通过也不会解除待办或授权重发。", "The worksheet replaces IDs with local aliases but retains synthetic values and proposals. Fill in the status, findings and evidence positions per case. Matching replies cannot clear holds or authorize retries.")}</p>
      <div className="sh-actions">
        <button type="button" onClick={() => download(advice.worksheet, "worksheet", sheetPin)}>{l("下载核对表", "Get worksheet")}</button>
        <button type="button" onClick={() => download(advice.template, "reply", data.pin)}>{l("下载答卷模板", "Get reply template")}</button>
      </div>
      <p>{l("接收人可从首页「只填核对表」打开。请另行发送核对表 SHA-256", "Open Worksheet only from the landing page. Send the worksheet SHA-256 separately")}<br />
        <code data-pin="worksheet">{sheetPin}</code></p>
      <label>{l("选填好的答卷 JSON，立即核对", "Select a completed JSON reply to check")}
        <input name="reply" type="file" accept=".json" disabled={reading} onChange={e => {
          const file = e.target.files?.[0];
          if (file) void check(file);
          e.target.value = "";
        }} /></label>
    </>}
    {error && <p role="alert">{error}</p>}
    {grade && <div role="status">
      <strong>{grade.matched ? l("答卷与证据相符", "Citations match") : l("答卷仍需修正", "Reply needs correction")}
        {" · "}{l("业务待查", "Business holds")} {grade.pending}</strong>
      <div className="sh-actions">{grade.results.filter(row => !row.matched).map(row =>
        <button key={row.case} type="button" onClick={() => inspect(row.case, followTarget(data, row).code)}>
          {row.case} · {row.errors.map(err => term(err, l)).join(" / ")}
          {!!row.missed?.length && <span> · {row.missed.map(c => term(c, l)).join(" / ")}</span>}
          {!!row.uncited?.length && <code> · {row.uncited.join(" · ")}</code>}
        </button>)}</div>
    </div>}
  </details>;
}
