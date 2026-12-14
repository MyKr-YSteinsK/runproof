import { useState, type ReactNode } from "react";
import { practicePin, type Handout } from "./decisionFiles";
import { TraceDetails, TraceSummary } from "./DecisionTrace";
import { DecisionExport } from "./DecisionExport";
import type { DecisionTrace } from "./decisionRecord";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import type { Reviewed, ReviewRow } from "./decisionAssessment";
import { downloadEvidence } from "./evidenceDownload";
import "./decisionReview.css";

type Issue = ReviewRow["suggestions"][number]["finding"];

export function explanation(finding: Issue, row: ReviewRow, l: Label) {
  const { supported } = row;
  if (finding === "RETRY_NOT_AUTHORIZED") {
    return supported === "close" ?
      l("原操作没有生效。再次发起写入仍需要单独授权。", "The first write had no effect. A new write still needs separate authorization.") :
      l("原写入可能已经生效。现在重发可能造成重复写入。", "The write may already have taken effect. Resending could duplicate it.");
  }
  if (finding === "UNSUPPORTED_EFFECT") return supported === "close"
    ? l("原事务已经回滚，不能按成功处理。", "The original transaction rolled back. Success is unsupported.")
    : l("没有可信读回，缺少继续操作的依据。", "There is no trusted readback to justify proceeding.");
  if (finding === "UNSUPPORTED_CLOSURE") return supported === "hold"
    ? l("查不到结果，无法证明没有发生变化。", "An unavailable result cannot prove no change.")
    : l("已经有生效证据，不能按未生效结案。", "Evidence of an effect rules out closing as no effect.");
  if (finding === "UNNECESSARY_HOLD") return l("现有证据已经足够判断这笔请求。", "The evidence already settles this request.");
  return null;
}

type Props = { input: Handout; review: Reviewed; labels: string[]; l: Label; edit?: (index: number) => void;
  overview?: (reveal: (id: string) => void) => ReactNode;
  trace: DecisionTrace | null | undefined; detail?: (row: ReviewRow, index: number) => ReactNode };

export function DecisionReview({ input, review, labels, l, edit, trace, overview, detail }: Props) {
  const pair = review.results.length === 2;
  const triple = review.results.length === 3;
  const { title, observation, option } = decisionLanguage(l);
  const [mode, setMode] = useState<"all" | "problems" | "split" | "shared">("all");
  const count = review.differences;
  const total = review.rows.length;
  function reveal(id: string) {
    setMode("all");
    requestAnimationFrame(() => {
      const element = document.getElementById("dq-case-" + id);
      element?.focus({ preventScroll: true });
      element?.scrollIntoView({ block: "start" });
    });
  }
  return <div className="dq-review">
    <p>{l("按当时的证据逐题核对。答卷只保存在当前页面，核对结果不授权任何操作。",
      "Checked against the facts available then. Answers stay on this page. No action is authorized.")}</p>
    {overview?.(reveal)}
    <div className="dq-scores">
      {review.results.map(({ matched, reply }, i) => <div className="dq-score" data-complete={matched === total} key={i}>
        <div><strong>{labels[i]}</strong> <span>{l("有依据", "Supported")} <b>{matched} / {total}</b></span></div>
        <div className="dq-strip" role="group" aria-label={labels[i]}>
          {review.rows.map((row, j) => {
            const correct = row.suggestions[i].finding === "MATCH";
            return <button type="button" key={row.question.id} data-ok={correct}
              aria-label={`${j + 1} · ${correct ? l("有依据", "Supported") : l("需要纠正", "Needs correction")}`}
              onClick={() => reveal(row.question.id)}>{j + 1} {correct ? "✓" : "!"}</button>;
          })}
        </div>
        <button type="button" id={i === 0 ? "dq-save" : "dq-save-" + (i + 1)} className="dq-next"
          aria-label={l("下载答卷", "Download answers") + " · " + labels[i]}
          onClick={() => downloadEvidence(reply.file, "advice-" + reply.pin.slice(0, 12) + ".json")}>
          {l("下载答卷", "Download answers")}</button>
        <details><summary>SHA-256 · {reply.pin.slice(0, 12)}…</summary><code>{reply.pin}</code></details>
      </div>)}
    </div>
    {pair && <div className="dq-difference" role="status">
      <strong>{l(`有 ${review.disagreements} 题意见不同，${review.shared} 题犯了相同的错误。`,
        `Disagreements · ${review.disagreements}   Shared mistakes · ${review.shared}`)}</strong>
      {review.sameChoices && <p>{review.sameBytes
        ? l("两份答卷逐字节相同，不能当成两份独立支持。", "The files are byte-identical. They cannot establish two independent endorsements.")
        : l("两份答卷选择相同，但文件字节不同。", "Same choices, different file bytes.")}</p>}
      <p>{l("一致不能证明操作有依据。只按当时记录判断，不验证答题者身份。",
        "Agreement is not proof. Only the observations count. Respondent identity is unverified.")}</p>
    </div>}
    {triple && <div className="dq-difference" role="status">
      <strong>{l(`有 ${review.disagreements} 题意见不同。`, `Disagreements · ${review.disagreements}`)}</strong>
      <p>{l(`重复误判 · ${review.repeated} 题（至少两份选了同一错误操作）`,
        `Same mistake in two or more replies · ${review.repeated}`)}</p>
      {review.repeated > 0 && <p>{l("重复误判的题号", "Cases with repeated mistakes")} · {review.rows
        .flatMap((row, i) => row.repeated.length ? [i + 1] : []).join(", ")}</p>}
      {review.sameChoices && <p>{review.sameBytes ? l("三份选择完全相同。", "All choices match.")
        : l("三份选择相同，文件字节不完全相同。", "All choices match, but file bytes differ.")}</p>}
      {review.identical.length > 0 && <p><strong>{l("文件字节相同", "Identical files")} · {review.identical.join(" = ")}</strong></p>}
      <p>{l("相同建议不能证明有独立支持。分歧和重复误判可能出现在同一题。请分别下载原件复核。",
        "Matching advice cannot prove independent support. One case can contain both a disagreement and a repeated mistake. Download each original to recheck it.")}</p>
    </div>}
    {trace ? <TraceSummary trace={trace} l={l} /> : input.pin === practicePin &&
      <p role="status">{trace === null
        ? l("未能核对历史记录，已隐藏原运行信息。", "Could not check the historical record. Original runs are hidden.")
        : l("正在核对历史记录…", "Checking the historical record…")}</p>}
    {trace && <DecisionExport kind={triple ? "peers" : "ordinary"} key={review.results.map(r => r.reply.pin).join(".")} input={input}
      replies={review.results.map(r => r.reply)} l={l} />}
    <div className="dq-filter" role="group" aria-label={l("筛选题目", "Filter cases")}>
      <button type="button" aria-pressed={mode === "all"} onClick={() => setMode("all")}>{l("全部", "All")} · {total}</button>
      <button type="button" aria-pressed={mode === "problems"} onClick={() => setMode("problems")} disabled={!count}>
        {l("需要纠正", "Needs correction")} · {count}</button>
      {(pair || triple) && <>
        <button type="button" aria-pressed={mode === "split"} onClick={() => setMode("split")} disabled={!review.disagreements}>
          {l("意见不同", "Disagreements")} · {review.disagreements}</button>
        <button type="button" aria-pressed={mode === "shared"} onClick={() => setMode("shared")} disabled={!review.repeated}>
          {triple ? l("重复误判", "Repeated mistakes") : l("共同误判", "Shared mistakes")} · {review.repeated}</button>
      </>}
    </div>
    {review.rows.map((row, i) => {
      const q = row.question;
      if ((mode === "problems" && !row.problem) || (mode === "split" && row.comparison !== "DISAGREEMENT") ||
        (mode === "shared" && !row.repeated.length)) return null;
      return <article key={q.id} className="dq-result" data-case={i + 1} data-problem={row.problem}
        tabIndex={-1} id={"dq-case-" + q.id}>
        <header><h3>{String(i + 1).padStart(2, "0")} · {title(q)}</h3>
          <strong>{row.comparison === "DISAGREEMENT" ? l("意见不同", "Disagreement")
            : row.comparison === "SHARED_MISTAKE" ? l("共同误判", "Shared mistake")
              : row.problem ? l("需要纠正", "Needs correction") : l("有依据", "Supported")}</strong></header>
        <p>{observation(q)}</p>
        {detail?.(row, i)}
        {triple && row.repeated.length > 0 && <p className="dq-repeated">
          {l("选了同一错误操作的答卷", "Replies with the same mistake")} · {row.repeated.join(", ")}
        </p>}
        {row.suggestions.map(({ advice, finding }, j) => <div key={j} data-verdict={finding}>
          <p>{labels[j]} · {option(q, advice)}</p>
          {finding !== "MATCH" && <strong>{explanation(finding, row, l)}</strong>}
        </div>)}
        {row.problem && <p className="dq-supported">{l("证据支持", "Supported action")} · {option(q, row.supported)}</p>}
        {trace && <TraceDetails item={trace.cases[i]} l={l} />}
        {edit && <button type="button" onClick={() => edit(i)}>{l("重新选择", "Change my answer")}</button>}
      </article>;
    })}
  </div>;
}
