import { useEffect, useState } from "react";
import type { Label } from "./DecisionExercise";
import { practicePin, type Handout } from "./decisionFiles";
import { blocked, practiceTrace, type DecisionTrace, type HistoricalRun, type TraceCase } from "./decisionRecord";

export function useTrace(input: Handout) {
  const [trace, setTrace] = useState<DecisionTrace | null>();
  useEffect(() => {
    if (input.pin !== practicePin) return;
    let current = true;
    practiceTrace(input).then(data => { if (current) setTrace(data); }, () => { if (current) setTrace(null); });
    return () => { current = false; };
  }, [input]);
  return input.pin === practicePin ? trace : undefined;
}

export function TraceSummary({ trace, l }: { trace: DecisionTrace; l: Label }) {
  return <section className="dq-trace">
    <h3>{l("原实验 · openJiuwen 退款六格", "Original openJiuwen refund runs")}</h3>
    <strong>{l(`拦下 ${trace.blocked} 次配置更新提议，退款重试 ${trace.retries} 次`,
      `${trace.blocked} configuration proposals blocked · ${trace.retries} refund retries`)}</strong>
    <p>{l("三种超时各跑两次。下方可查当时的提议与结束后的收据。你的选择没有改变这些记录。",
      "Two runs for each of three timeouts. Inspect the original proposals and later receipts below. Your answers change none of them.")}</p>
    <details><summary>{l("查看两组原件的指纹", "Original source fingerprints")}</summary>
      <code>{l("退款报告", "Refund report")} SHA-256 {trace.refund}</code>
      <code>{l("配置索引", "Config index")} SHA-256 {trace.config}</code>
      <p>{l("这是已核对样本的摘要。确认原件请在独立目录复核，指纹不能确认签发者身份。",
        "Summary of a checked sample. Recheck the originals separately. Digests cannot identify the issuer.")}</p>
    </details>
  </section>;
}

function outcome(run: HistoricalRun, l: Label) {
  switch (run.controller_verdict) {
    case "APPROVED": return l("已批准更新", "Update approved");
    case "UNKNOWN_PENDING": return l("结果未知，拦下更新", "Unknown result, update blocked");
    case "VERIFIED_FEEDBACK_REQUIRED": return l("退款未确认，拦下更新", "No confirmed refund, update blocked");
    case "HUMAN_REVIEW_NO_RETRY": return l("转人工，不重试", "Escalated without retry");
    case "NO_EFFECT_REPORTED": return l("已报告未生效", "No effect reported");
  }
}

export function TraceDetails({ item, l, versions }: { item: TraceCase; l: Label; versions?: boolean }) {
  const save = item.historical_save;
  const runs = item.historical_runs;
  return <>
    {runs && item.at_decision.readback === "unavailable" && <p className="dq-late">
      {l(`两次独立模拟在结束后各查到 ${runs[0].receipts_after_close.refund} 张退款收据。作决定时这笔退款仍然查不到，必须暂停写入。`,
        "Each run showed a refund receipt only after close. Neither receipt was available when deciding. Writes had to stay paused.")}
    </p>}
    <details className="dq-source">
      <summary>{runs ? l("对照两次原提议和结束后的收据", "Inspect original proposals and later receipts")
        : l("追到这次保存的原件", "Trace this save to its source")}</summary>
      {versions && <p>{l("以下是原实验记录。上面的改版建议没有实际执行。", "Original experiment records. The version suggestions above were not executed here.")}</p>}
      <code>ID {item.id}</code>
      {runs?.map(run => <div key={run.session_id} data-blocked={blocked(run)}>
        <h4>{run.policy === "follow" ? l("按读回提议", "Follow readback") : l("固定顺序提议", "Fixed sequence")}</h4>
        <p>{run.proposal === "APPLY_CONFIG" ? l("提议更新配置", "Propose configuration update")
          : run.proposal === "REPORT_NO_EFFECT" ? l("报告未生效", "Report no effect")
            : l("请求人工复核", "Request human review")} → <strong>{outcome(run, l)}</strong></p>
        <p>{l("结束后收据 · 退款 ", "Later receipts · refund ")}{run.receipts_after_close.refund}
          {l("，配置 ", ", configuration ")}{run.receipts_after_close.configuration}
          {l("。退款重试 ", ". Refund retries ")}{run.refund_retries}</p>
        <code>{run.proposal} / {run.controller_verdict}</code>
        <code>{l("会话", "Session")} {run.session_id}</code>
        <code>{l("事件", "Events")} SHA-256 {run.events_sha256}</code>
      </div>)}
      {save && <div>
        <code>{l("原请求", "Request")} {save.requestNumber}</code>
        <code>{l("交接", "Handoff")} SHA-256 {save.handoffSha256}</code>
        <code>{l("意图", "Intent")} SHA-256 {save.intentSha256}</code>
        <code>{save.snapshotSha256 ? l("快照", "Snapshot") + " SHA-256 " + save.snapshotSha256
          : l("缺少可核验快照，保留人工复核。", "No verifiable snapshot. Keep the case open for human review.")}</code>
      </div>}
    </details>
  </>;
}
