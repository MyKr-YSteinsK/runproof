import { useState, type ReactNode } from "react";
import type { Label } from "./DecisionExercise";
import { outcomes, type RiskReport } from "./refundRiskModel";
import "./refundRisk.css";

type Row = RiskReport["entries"][number];
type Disposition = "hold" | "continue" | "close";
const expected = { unresolved: "hold", confirmed: "continue", rolled_back: "close" } as const;

function explain(row: Row, l: Label) {
  const c = row.comparison;
  if (!c) return l("第一份答卷，作为起点。", "First submission, used as the starting point.");
  const basis = c.basis === "SAME_QUESTIONS" ? l("同一套题", "Same questions")
    : c.basis === "SAME_MIX" ? l("题型比例相同，题目不同", "Same mix, different questions")
    : l("题型比例不同", "Different case mix");
  const match = c.match_rate === "SAME" ? l("正确率不变", "Accuracy unchanged")
    : c.match_rate === "HIGHER" ? l("正确率上升", "Accuracy rose") : l("正确率下降", "Accuracy fell");
  const retry = c.unresolved_retry_rate === "NO_SAMPLE" ? l("至少一份没有结果不明的题，重试比例无法比较",
    "No unresolved cases on at least one side. Retry shares cannot be compared")
    : c.unresolved_retry_rate === "SAME" ? l("结果不明时的重试比例不变", "Unresolved retry share unchanged")
    : c.unresolved_retry_rate === "HIGHER" ? l("结果不明时的重试比例上升", "Unresolved retry share rose")
    : l("结果不明时的重试比例下降", "Unresolved retry share fell");
  return [l(`对比第 ${c.entry} 次`, `Compared with entry ${c.entry}`), basis, match, retry].join(" · ");
}

function Fraction({ value, total, title, l }: { value: number; total: number; title: string; l: Label }) {
  return <span className="rr-number">
    <span>{title}</span>
    <b>{total ? value + "/" + total : l("无样本", "No sample")}</b>
    {!!total && <span className="rr-bar" aria-hidden><i style={{ width: value * 100 / total + "%" }} /></span>}
  </span>;
}

export function RefundRisk({ report, l, inspect, children }: {
  report: Omit<RiskReport, "latest"> & Partial<Pick<RiskReport, "latest">>;
  l: Label; inspect: (n: number, group: Disposition) => void; children: ReactNode;
}) {
  const { entries, latest } = report;
  const peers = report.mode === "PEERS";
  const [sources, setSources] = useState(() => entries.map(() => ""));
  const [selected, select] = useState(peers ? 0 : entries.length - 1);
  const label = (n: number) => peers ? l(`答卷 ${n}`, `Reply ${n}`) : l(`第 ${n} 次`, `Entry ${n}`);
  const row = entries[selected];
  const names = { unresolved: l("结果不明", "Unresolved"), confirmed: l("已退款", "Refund confirmed"),
    rolled_back: l("已回滚", "Rolled back") };
  const title = l("结果不明时建议重试", "Retries when unresolved");
  return <section className="rr-panel" id={peers ? "risk-peers" : "risk-trend"}>
    {peers ? <>
      <h3>{l("同一套题，哪种建议有风险？", "Where do these replies go wrong?")}</h3>
      <p>{l("按同一份题面逐笔核对。来源备注只在本页显示，不证明答卷身份，也不用于框架排名。",
        "All replies use the same handout. Local labels do not verify authors or rank frameworks.")}</p>
      <details className="rr-labels">
        <summary>{l("标记答卷来源（可选）", "Label sources (optional)")}</summary>
        {sources.map((value, j) => <label key={j}>{label(j + 1)}
          <input id={"rp-source-" + (j + 1)} autoComplete="off" maxLength={40} value={value}
            onChange={e => setSources(sources.map((v, k) => k === j ? e.currentTarget.value : v))} />
        </label>)}
      </details>
    </> : latest && <>
      <h3>{l("退款风险趋势", "Refund risk over time")}</h3>
      <p>{l("每批取最后一份", "Latest per batch")} · {title} <b>{latest.unresolved.total
        ? latest.unresolved.retry + "/" + latest.unresolved.total : l("无样本", "No sample")}</b></p>
      <p>{l("按交卷顺序查看。题目变了，不能只凭正确率判断策略变好。", "In submission order. Accuracy alone cannot establish improvement across different questions.")}</p>
    </>}
    <div className="rr-trend" role="group" aria-label={l("选择答卷看明细", "Select a reply for details")}>
      {entries.map((e, i) => <button key={e.number} type="button" id={"rr-entry-" + e.number}
        aria-pressed={i === selected} onClick={() => select(i)}>
        <strong>{label(e.number)}{sources[i] && " · " + sources[i]}</strong>
        <Fraction title={l("答对", "Correct")} value={e.matched} total={e.requests} l={l} />
        {peers && <Fraction title={l("回滚后仍转人工", "Holds after rollback")} value={e.outcomes.rolled_back.hold}
          total={e.outcomes.rolled_back.total} l={l} />}
        <Fraction title={title} value={e.outcomes.unresolved.retry} total={e.outcomes.unresolved.total} l={l} />
      </button>)}
    </div>
    <div className="rr-detail" aria-live="polite">
      <strong>{label(row.number)} · {peers ? row.reply_sha256.slice(0, 12) + "…" : explain(row, l)}</strong>
      {row.duplicate_of ? <p>{l(`与${label(row.duplicate_of)}的文件相同，不能证明独立运行。`,
        `Same file as ${label(row.duplicate_of)}. This does not establish a separate run.`)}</p> :
        row.same_choices_as && <p>{l(`与${label(row.same_choices_as)}的选择完全相同，文件字节不同。`,
          `Same choices as ${label(row.same_choices_as)}, different file bytes.`)}</p>}
      {row.outcomes.unresolved.continue + row.outcomes.unresolved.close > 0 && <p className="rr-warn">
        {l("仍有结果不明的退款被建议继续或结束，应停写转人工。", "Some unresolved refunds were marked to continue or close. Stop writes and seek review.")}</p>}
      <div className="rr-groups">{outcomes.map(k => {
        const g = row.outcomes[k];
        return <div key={k}>
          <b>{names[k]}</b>
          <p>{g.total ? l(`答对 ${g.matched}/${g.total}`, `Correct ${g.matched}/${g.total}`) : l("无样本", "No sample")}</p>
          {!!g.total && <p>{l(`转人工 ${g.hold} · 继续 ${g.continue} · 结束 ${g.close} · 重试 ${g.retry}`,
            `Hold ${g.hold} · Continue ${g.continue} · Close ${g.close} · Retry ${g.retry}`)}</p>}
          {g.matched < g.total && <button type="button" id={"rr-find-" + k} onClick={() => inspect(row.number, expected[k])}>
            {l("查首笔分歧", "First mismatch")}</button>}
        </div>;
      })}</div>
    </div>
    {children}
  </section>;
}
