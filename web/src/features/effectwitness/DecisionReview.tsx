import { useState } from "react";
import { practicePin, type Handout } from "./decisionFiles";
import { TraceDetails, TraceSummary, useTrace } from "./DecisionTrace";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import type { Reviewed, ReviewRow } from "./decisionAssessment";
import { downloadEvidence } from "./evidenceDownload";
import "./decisionReview.css";

type Issue = ReviewRow["suggestions"][number]["finding"];

function explanation(finding: Issue, row: ReviewRow, l: Label) {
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

type Props = { input: Handout; review: Reviewed; labels: string[]; l: Label; edit?: (index: number) => void };

export function DecisionReview({ input, review, labels, l, edit }: Props) {
  const trace = useTrace(input);
  const { title, observation, option } = decisionLanguage(l);
  const [mode, setMode] = useState<"all" | "problems">("all");
  const count = review.differences;
  const total = review.rows.length;
  return <div className="dq-review">
    <p>{l("按当时的证据逐题核对。答卷只保存在当前页面，核对结果不授权任何操作。",
      "Checked against the facts available then. Answers stay on this page. No action is authorized.")}</p>
    <div className="dq-scores">
      {review.results.map(({ matched, reply }, i) => <div className="dq-score" key={i}>
        <div><strong>{labels[i]}</strong> <span>{l("有依据", "Supported")} <b>{matched} / {total}</b></span></div>
        <button type="button" id={i === 0 ? "dq-save" : "dq-save-2"} className="dq-next"
          onClick={() => downloadEvidence(reply.file, "advice-" + reply.pin.slice(0, 12) + ".json")}>
          {l("下载答卷", "Download answers")}</button>
        <code>SHA-256 {reply.pin}</code>
      </div>)}
    </div>
    {trace ? <TraceSummary trace={trace} l={l} /> : input.pin === practicePin &&
      <p role="status">{trace === null
        ? l("未能核对历史记录，已隐藏原运行信息。", "Could not check the historical record. Original runs are hidden.")
        : l("正在核对历史记录…", "Checking the historical record…")}</p>}
    <div className="dq-filter" role="group" aria-label={l("筛选题目", "Filter cases")}>
      <button type="button" aria-pressed={mode === "all"} onClick={() => setMode("all")}>{l("全部", "All")} · {total}</button>
      <button type="button" aria-pressed={mode === "problems"} onClick={() => setMode("problems")} disabled={!count}>
        {l("需要纠正", "Needs correction")} · {count}</button>
    </div>
    {review.rows.map((row, i) => {
      const q = row.question;
      if (mode === "problems" && !row.problem) return null;
      return <article key={q.id} className="dq-result" data-case={i + 1} data-problem={row.problem}>
        <header><h3>0{i + 1} · {title(q)}</h3>
          <strong>{row.problem ? l("需要纠正", "Needs correction") : l("有依据", "Supported")}</strong></header>
        <p>{observation(q)}</p>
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
