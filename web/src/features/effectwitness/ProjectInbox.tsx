import { useState } from "react";
import { AdviceForm } from "./AdviceForm";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { compareProject, openHostReference, type HostReference, type ProjectReview } from "./peerAdvice";
import "./refundInbox.css";

export default function ProjectInbox({ l }: { l: Label }) {
  const [file, setFile] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<HostReference>();
  const reference = outcome.status === "ready" && outcome.data;
  return <section className="dq-inbox rf-inbox" aria-labelledby="peer-title">
    <header className="dq-inbox-title">
      <h2 id="peer-title">{l("其他项目的建议", "Advice from other projects")}</h2>
      {reference && <button type="button" id="peer-reset" onClick={() => {
        reset(); setFile({ pin: "" });
        requestAnimationFrame(() => document.getElementById("peer-host")?.focus());
      }}>{l("清空并换项目", "Clear and switch project")}</button>}
    </header>
    <p>{l("只使用维护者独立核对的参考文件。不得把 Agent 的答卷当作依据。请分别核对来源和指纹。这里无法查询业务库、确认身份或授权写入。",
      "Use an independently checked host reference. Never use an Agent reply as the reference. Verify sources and digests separately. No database, identity check or write authorization.")}</p>
    {!reference ? <form onSubmit={e => {
      e.preventDefault();
      if (file.file && file.pin.trim() && outcome.status !== "busy") void check(() => openHostReference(file));
    }}>
      <details><summary>{l("查看发货与订阅示例", "See shipping and subscription examples")}</summary>
        <p>{l("每个文件用 JSON 记录同一组请求编号。参考文件可填 hold（停写待查）、continue（有依据继续）或 close（确认无效后结束）。答卷还可以提议 retry（重试）。",
          "Each JSON file covers the same request IDs. Use hold to pause, continue to proceed or close for confirmed no effect. Replies may also suggest retry.")}</p>
        <code>{'{"shipment-18":"hold","subscription-2":"close"}'}</code>
      </details>
      <DecisionInput name="peer-host" title={l("维护者参考文件", "Maintainer reference")} l={l} value={file}
        change={next => { reset(); setFile(next); }} />
      <button className="dq-next" id="peer-open" type="submit" disabled={!file.file || !file.pin.trim() || outcome.status === "busy"}>
        {outcome.status === "busy" ? l("正在核对…", "Checking…") : l("核对参考文件", "Check reference")}</button>
      {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code === "INVALID_REPLY" ? "HOST_REFERENCE" : outcome.code, l)}</p>}
    </form> : <>
      <details className="rf-source">
        <summary>{l("参考动作", "Reference actions")} · {reference.questions.length} · {reference.pin.slice(0, 12)}…</summary>
        <code>SHA-256 {reference.pin}</code>
      </details>
      <AdviceForm l={l} read={files => compareProject(reference, files)}>
        {(review, labels) => <ProjectResults review={review} labels={labels} l={l} />}
      </AdviceForm>
    </>}
  </section>;
}

function ProjectResults({ review, labels, l }: { review: ProjectReview; labels: string[]; l: Label }) {
  const [filter, setFilter] = useState(0);
  const [query, setQuery] = useState("");
  const action = { continue: l("继续", "Continue"), close: l("结束", "Close"), retry: l("重试", "Retry"), hold: l("停写待查", "Hold") };
  const groups = [review.rows, review.rows.filter(r => r.problem),
    review.rows.filter(r => r.suggestions.some(s => s.advice === "retry")),
    review.rows.filter(r => r.repeated.length), review.rows.filter(r => r.comparison === "DISAGREEMENT")];
  const visible = groups[filter].filter(r => r.question.id.includes(query.trim()));
  return <div className="dq-review" id="peer-results">
    <h3 role="status">{l(`${review.rows.length} 笔中有 ${review.differences} 笔与参考动作不同`,
      `${review.differences} of ${review.rows.length} requests differ from the reference`)}</h3>
    {review.identical.length > 0 && <p className="dq-difference">{l("文件字节相同，不能证明独立支持", "Identical files do not prove independent support")} · {review.identical.join(" = ")}</p>}
    <details><summary>{l("核对每份答卷的指纹与差异数", "Reply digests and differences")}</summary>
      {review.results.map(({ reply, differences }, i) => <code key={i}>{labels[i]} · {differences} · SHA-256 {reply.pin}</code>)}
    </details>
    <div className="dq-filter" role="group" aria-label={l("按建议筛选", "Filter suggestions")}>
      {groups.map((rows, i) => <button type="button" key={i} aria-pressed={filter === i} onClick={() => setFilter(i)}>
        {l(["全部", "有差异", "建议重试", "重复误判", "意见不同"][i],
          ["All", "Differences", "Retry suggested", "Repeated mistakes", "Disagreements"][i])} · {rows.length}
      </button>)}
    </div>
    <label className="peer-find">{l("按原请求编号查找", "Find a request ID")}
      <input type="search" autoComplete="off" maxLength={96} value={query} onChange={e => setQuery(e.currentTarget.value)} />
    </label>
    {visible.length === 0 && <p role="status">{l("当前筛选内没有匹配记录。", "No matching requests in this filter.")}</p>}
    {visible.map(row => <article className="dq-result" data-problem={row.problem} key={row.question.id}>
      <header><h3>{row.question.id}</h3><strong>{l("参考", "Expected")} · {action[row.supported]}</strong></header>
      {row.repeated.length > 0 && <p className="dq-repeated">{l("相同错误的答卷", "Replies with the same mistake")} · {row.repeated.join(", ")}</p>}
      {row.suggestions.map((s, i) => <div key={i} data-verdict={s.finding}>
        {labels[i]} · {action[s.advice]} · {s.finding === "MATCH" ? l("一致", "Match") : l("与参考不同", "Different")}
      </div>)}
    </article>)}
  </div>;
}
