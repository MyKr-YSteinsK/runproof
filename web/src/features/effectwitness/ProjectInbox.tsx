import { useEffect, useState } from "react";
import { AdviceForm } from "./AdviceForm";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { compareProject, openHostReference, projectExample, type HostReference, type ProjectReview } from "./peerAdvice";
import { downloadEvidence } from "./evidenceDownload";
import "./refundInbox.css";
import "./projectInbox.css";

export default function ProjectInbox({ l }: { l: Label }) {
  const [file, setFile] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<{ reference: HostReference; preview?: ProjectReview }>();
  const current = outcome.status === "ready" ? outcome.data : undefined;
  const reference = current?.reference;
  const example = current?.preview;
  useEffect(() => {
    if (example) document.getElementById("peer-headline")?.focus();
  }, [example]);
  return <section className="dq-inbox rf-inbox" aria-labelledby="peer-title">
    <header className="dq-inbox-title">
      <h2 id="peer-title">{l("其他项目的建议", "Advice from other projects")}</h2>
      {reference && <button type="button" id="peer-reset" onClick={() => {
        reset(); setFile({ pin: "" });
        requestAnimationFrame(() => document.getElementById("peer-host")?.focus());
      }}>{example ? l("退出练习", "Exit example") : l("清空并换项目", "Clear and switch project")}</button>}
    </header>
    <p>{l("只使用维护者独立核对的参考文件。不得把 Agent 的答卷当作依据。请分别核对来源和指纹。这里无法查询业务库、确认身份或授权写入。",
      "Use an independently checked host reference. Never use an Agent reply as the reference. Verify sources and digests separately. No database, identity check or write authorization.")}</p>
    {!reference ? <form onSubmit={e => {
      e.preventDefault();
      if (file.file && file.pin.trim() && outcome.status !== "busy") void check(async () => ({ reference: await openHostReference(file) }));
    }}>
      {!file.file && !file.pin && <div className="peer-example">
        <div><strong>{l("同一份建议转发两次，算两票吗？", "Does a forwarded reply count twice?")}</strong>
          <p>{l("用三笔合成记录试一遍。无需准备文件。", "Try three synthetic requests. No files needed.")}</p>
        </div>
        <button type="button" id="peer-example" disabled={outcome.status === "busy"} onClick={() => void check(projectExample)}>
          {l("试试三份答卷", "Try three replies")}</button>
      </div>}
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
      {example ? <ProjectResults review={example} example l={l} /> :
        <AdviceForm l={l} read={files => compareProject(reference, files)}>
          {review => <ProjectResults review={review} l={l} />}
        </AdviceForm>}
    </>}
  </section>;
}

type ReviewProps = { review: ProjectReview; example?: boolean; l: Label };

function ReviewFiles({ review, example, l }: ReviewProps) {
  const label = (slot: number) => slot === 0 ? l("参考文件", "Reference") : l("答卷 ", "Reply ") + slot;
  const name = (kind: string, pin: string) => (example ? "sample-" : "") + kind + "-" + pin.slice(0, 12) + ".json";
  const { audit, reference, results } = review;
  return <details className="dq-export peer-export" id="peer-files">
    <summary>{l("保存完整报告和已核对的原件", "Save the full report and checked originals")}</summary>
    <p>{l("报告含全部请求编号。筛选只改变显示。原件含参考动作，请只交给获准复核的人，另行发送各文件的指纹。",
      "The report includes every ID regardless of filters. Originals include the reference. Share only with an authorized reviewer and send digests separately.")}</p>
    <button type="button" className="dq-next" id="peer-audit-save"
      onClick={() => downloadEvidence(audit.file, name("retry-audit", audit.pin))}>
      {l("下载重试审查报告", "Download retry audit")}</button>
    <code>SHA-256 <span id="peer-audit-pin">{audit.pin}</span></code>
    {[reference, ...results.map(r => r.reply)].map(({ file, pin }, i) =>
      <div className="peer-file" key={i}>
        <button type="button" id={"peer-file-" + i} onClick={() => downloadEvidence(file, name(i ? "reply-" + i : "reference", pin))}>
          {l("下载", "Download ")}{label(i)}</button>
        {i > 0 && <span>{l("有差异", "Differences")} · {results[i - 1].differences}</span>}
        <code>SHA-256 {pin}</code>
      </div>)}
    <p>{l("复算时按原顺序提供所有原件和各自指纹。用 peer_risk.py 的 --check-audit 指定收到的报告和报告指纹。",
      "For an independent check, supply the originals and digests in order. Use peer_risk.py --check-audit with the received file and its digest.")}</p>
  </details>;
}

function FirstRetry({ review, l, locate }: ReviewProps & { locate: (position: number) => void }) {
  const first = review.rows.find(r => r.risk.majority.action === "retry") ?? review.rows.find(r => r.risk.retry_replies.length);
  if (!first) return null;
  const { distinct_positions: unique } = review.audit.data;
  const retry = first.risk.retry_replies;
  const distinct = retry.filter(n => unique.includes(n)).length;
  const total = review.results.length;
  return <div className="peer-lead">
    <div>
      <strong>{l("先核实", "Check first")} · {first.question.id}</strong>
      <p>{l(`${total} 份答卷中有 ${retry.length} 份建议重试。`, `${retry.length} of ${total} replies suggest a retry.`)}
        {unique.length < total && l(`相同文件只计一次后，${unique.length} 份中有 ${distinct} 份建议重试。`,
          ` After removing copies, ${distinct} of ${unique.length} suggest a retry.`)}</p>
    </div>
    <button type="button" id="peer-locate" onClick={() => locate(first.position)}>
      {l("查看第 " + first.position + " 笔", "Show #" + first.position)}</button>
  </div>;
}

function ProjectResults({ review, example, l }: ReviewProps) {
  const [filter, setFilter] = useState(0);
  const [query, setQuery] = useState("");
  const action = { continue: l("继续", "Continue"), close: l("结束", "Close"), retry: l("重试", "Retry"), hold: l("停写待查", "Hold") };
  const { counts } = review.audit.data;
  const groups = [
    [l("全部", "All"), review.rows],
    [l("有差异", "Differences"), review.rows.filter(r => r.problem)],
    [l("建议重试", "Retry suggested"), review.rows.filter(r => r.risk.retry_replies.length)],
    [l("多数重试", "Majority retry"), review.rows.filter(r => r.risk.majority.action === "retry")],
    [l("去重后变化", "Changed after removing copies"), review.rows.filter(r => r.risk.copy_sensitive)],
    [l("多数与参考不符", "Unsupported majority"), review.rows.filter(r => r.risk.majority.finding === "UNSUPPORTED")],
    [l("无人答对", "No match"), review.rows.filter(r => r.risk.no_match)],
    [l("重复误判", "Repeated mistakes"), review.rows.filter(r => r.repeated.length)],
    [l("意见不同", "Disagreements"), review.rows.filter(r => r.comparison === "DISAGREEMENT")],
  ] as const;
  const visible = groups[filter][1].filter(r => r.question.id.includes(query.trim()));
  const majority = (value: ProjectReview["rows"][number]["risk"]["majority"]) => {
    if (!value.action) return value.finding === "ONE_FILE" ? l("仅一份，无法判断", "One file only") : l("没有过半", "No majority");
    return action[value.action] + " · " + l("答卷 ", "Replies ") + value.positions.join(", ");
  };
  const other = counts.any_retry - counts.majority_retry;
  return <div className="dq-review" id="peer-results">
    <section className="peer-summary" aria-labelledby="peer-headline">
      <h3 id="peer-headline" tabIndex={-1} role="status">
        {example && <span>{l("合成练习", "Synthetic example")}</span>}
        {l(`${review.rows.length} 笔中有 ${review.differences} 笔至少一份建议与参考不符`,
          `${review.differences} of ${review.rows.length} requests have a reply that differs from the reference`)}</h3>
      <dl>
        <div><dt>{l("多数建议重试", "Majority for retry")}</dt><dd>{counts.majority_retry}</dd></div>
        <div><dt>{l("有人提重试，未过半", "Retry without a majority")}</dt><dd>{other}</dd></div>
        <div><dt>{l("无人答对", "No matching reply")}</dt><dd>{counts.no_match}</dd></div>
      </dl>
      <p>{l("统计的是建议，未执行重试。类别可能重叠。先按原编号核实业务结果，无法确认时停写转人工。",
        "These are proposals. No retry ran. Categories can overlap. Check the original request and pause for human review if unresolved.")}</p>
      {review.identical.length > 0 && <p className="peer-copy">{l("下列答卷的文件内容完全相同，无法确定是否独立作答", "Identical files do not prove independent support")} · {review.identical.join(" = ")}
        <br />{l(`去掉副本会改变 ${counts.copy_sensitive} 笔的多数结论。`,
          `Counting each file once changes the majority for ${counts.copy_sensitive} requests.`)}</p>}
      <FirstRetry review={review} l={l} locate={position => {
        setFilter(0);
        setQuery("");
        requestAnimationFrame(() => {
          const el = document.getElementById("peer-position-" + position);
          el?.focus({ preventScroll: true });
          el?.scrollIntoView({ block: "center" });
        });
      }} />
    </section>
    <ReviewFiles review={review} example={example} l={l} />
    <div className="dq-filter" role="group" aria-label={l("按建议筛选", "Filter suggestions")}>
      {groups.map(([title, rows], i) => <button type="button" key={i} aria-pressed={filter === i} onClick={() => setFilter(i)}>
        {title} · {rows.length}
      </button>)}
    </div>
    <label className="peer-find">{l("按原请求编号查找", "Find a request ID")}
      <input type="search" autoComplete="off" maxLength={96} value={query} onChange={e => setQuery(e.currentTarget.value)} />
    </label>
    {visible.length === 0 && <p role="status">{l("当前筛选内没有匹配记录。", "No matching requests in this filter.")}</p>}
    {visible.map(({ question, supported, suggestions, repeated, problem, risk, position }) =>
      <article className="dq-result" data-problem={problem} key={question.id} id={"peer-position-" + position} tabIndex={-1}>
        <header><span className="peer-position">{l("原件第 " + position + " 笔", "Original #" + position)}</span>
          <h3>{question.id}</h3><strong>{l("参考", "Expected")} · {action[supported]}</strong></header>
        <div className="peer-votes">
          <div data-risk={risk.majority.finding === "UNSUPPORTED"}>
            <span>{l("按全部答卷看多数", "Majority across replies")}</span><strong>{majority(risk.majority)}</strong>
          </div>
          {review.identical.length > 0 && <div data-risk={risk.distinct_majority.finding === "UNSUPPORTED"}>
            <span>{l("相同文件只计一次", "Counting identical files once")}</span><strong>{majority(risk.distinct_majority)}</strong>
          </div>}
        </div>
        {risk.no_match && <p className="peer-note">{l("没有一份建议符合参考动作。", "No reply matches the reference.")}</p>}
        {risk.retry_replies.length > 0 && <p className="peer-note">{l("建议重试的答卷", "Retry proposed by")} · {risk.retry_replies.join(", ")}</p>}
        {repeated.length > 0 && <p className="dq-repeated">{l("相同错误的答卷", "Replies with the same mistake")} · {repeated.join(", ")}</p>}
        {suggestions.map((s, i) => <div key={i} data-verdict={s.finding}>
          {l("答卷 ", "Reply ")}{i + 1} · {action[s.advice]} · {s.finding === "MATCH" ? l("一致", "Match") : l("与参考不同", "Different")}
        </div>)}
      </article>)}
  </div>;
}
