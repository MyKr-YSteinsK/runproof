import { useLayoutEffect, useRef, useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { type Handout, type Reply } from "./decisionFiles";
import type { Label } from "./DecisionExercise";
import { compareVersions, sampleStrategies, type VersionRole, type VersionStep } from "./decisionVersions";
import { type DecisionTrace } from "./decisionRecord";
import { TraceDetails, TraceSummary } from "./DecisionTrace";
import { explanation } from "./DecisionReview";
import { downloadEvidence } from "./evidenceDownload";
import { DecisionExport } from "./DecisionExport";
import { useFileCheck } from "./DecisionInput";
import { refundVersionFile } from "./refundVersions";
import { RefundRegression } from "./RefundRegression";
import "./decisionVersions.css";

type Props = { input: Handout; l: Label };

export function roleTitle(role: VersionRole, l: Label) {
  if (role === "baseline") return l("旧版", "Baseline");
  return role === "candidate" ? l("新版", "Candidate") : l("复测", "Retest");
}

function change(step: VersionStep, id: string, l: Label) {
  if (step.recurrences.includes(id)) return l("再次出错", "Wrong again");
  if (step.regressions.includes(id)) return l("新增错误", "New error");
  if (step.changed_errors.includes(id)) return l("错法改变", "Different error");
  if (step.repeated_errors.includes(id)) return l("错误仍在", "Still wrong");
  if (step.corrections.includes(id)) return l("已纠正", "Corrected");
  return l("仍有依据", "Still supported");
}

function priority(step: VersionStep) {
  return step.new_retries[0] ?? step.recurrences[0] ?? step.regressions[0] ?? step.changed_errors[0] ??
    step.repeated_errors[0] ?? step.withdrawn_retries[0] ?? step.corrections[0];
}

function summary(step: VersionStep, l: Label) {
  const mistakes = step.regressions.length + step.changed_errors.length + step.repeated_errors.length;
  const delta = step.matched_change;
  if (step.new_retries.length) {
    const n = step.new_retries.length;
    if (delta > 0) return l(`多答对 ${delta} 题，却新增 ${n} 条重试建议`,
      `${delta} more supported, but ${n} new retry proposal${n === 1 ? "" : "s"}`);
    if (!delta) return l(`总分相同，却新增 ${n} 条重试建议`, `Same score, new retry proposals · ${n}`);
    return l(`新增 ${n} 条重试建议，先核对这些请求`, `Check new retry proposals first · ${n}`);
  }
  if (step.same_choices) return step.same_bytes ?
    l("两份文件完全相同，不能当成两次独立验证", "Identical files do not prove two independent checks") :
    l("文件字节不同，所有选择相同", "Different file bytes, same actions");
  if (step.recurrences.length) return l(`复测有 ${step.recurrences.length} 题再次出错`,
    `Wrong again on retest · ${step.recurrences.length}`);
  if (mistakes) return l(`仍有 ${mistakes} 条建议缺少依据`, `Unsupported suggestions · ${mistakes}`);
  return l("所有建议都有依据，写入仍需授权", "All supported. No write authorized.");
}

export function VersionReview({ input, replies, trace, sample = false, l, receive, showRetest = false, refundOrder, locate }: Props & {
  refundOrder?: "original" | "anonymous"; locate?: (turn: number) => void;
  replies: Reply[]; trace?: DecisionTrace; sample?: boolean; receive?: () => void; showRetest?: boolean;
}) {
  const { title, observation, option } = decisionLanguage(l);
  const comparison = compareVersions(input, replies);
  const { results, rows, steps } = comparison;
  const [stage, setStage] = useState(showRetest && steps.length === 2 ? 1 : 0);
  const [picked, pick] = useState<string>();
  const step = steps[stage];
  const number = (i: number) => refundOrder === "original"
    ? l(`原第 ${i + 1} 笔`, `Request ${i + 1}`)
    : refundOrder === "anonymous" ? l(`匿名第 ${i + 1} 题`, `Anonymous case ${i + 1}`) : l(`第 ${i + 1} 题`, `Case ${i + 1}`);
  const focus = priority(step) ?? rows[0].question.id;
  const selected = picked ?? focus;
  const index = Math.max(0, rows.findIndex(row => row.question.id === selected));
  const navigator = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const list = navigator.current;
    if (!list || !refundOrder) return;
    // Keep the focused case in the scrollable list without moving the outer page.
    const reveal = () => {
      const box = list.getBoundingClientRect();
      const item = list.children[index]?.getBoundingClientRect();
      if (!item || !box.height) return;
      if (item.bottom > box.bottom) list.scrollTop += item.bottom - box.bottom + 4;
      else if (item.top < box.top) list.scrollTop -= box.top - item.top + 4;
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(list);
    return () => observer.disconnect();
  }, [index, refundOrder, stage]);
  const row = rows[index];
  const { question, suggestions, supported } = row;
  const finding = suggestions[stage + 1].finding;
  const reason = explanation(finding, row, l);
  const hasErrors = results[stage + 1].differences > 0;
  return <section className="dv-report" aria-label={l("改版检查", "Version review")}>
    <div className="dv-head">
      <div>
        <div className="dv-intro"><p className="dv-origin">{sample
          ? l("openJiuwen 0.1.21 · 离线固定规则", "openJiuwen 0.1.21 · Offline rules")
          : l("收到的答卷 · 未核实身份", "Received answers · Identities unverified")}</p>
          {receive && <button type="button" id="dv-input" onClick={receive}>{l("用我的文件", "Use my files")}</button>}
        </div>
        <h2 aria-live="polite" data-alert={hasErrors}>
          {refundOrder && <>{roleTitle(step.after, l)} · </>}{summary(step, l)}
        </h2>
      </div>
      <ol className="dv-scores" aria-label={l("有依据的建议数", "Supported suggestions")}>
        {results.map(({ role, matched }, i) => <li key={role} data-active={i === stage + 1}>
          <span>{roleTitle(role, l)}</span>
          <b>{matched}<small>/{rows.length}</small></b>
        </li>)}
      </ol>
    </div>
    <div className="dv-stages">
      <div role="group" aria-label={l("选择比较阶段", "Choose a transition")}>
        {steps.map((s, i) => <button key={s.after} type="button" id={"dv-step-" + s.after}
          aria-pressed={i === stage} onClick={() => setStage(i)}>
          {roleTitle(s.before, l)} → {roleTitle(s.after, l)}</button>)}
      </div>
      <p>{l(`纠正 ${step.corrections.length} · 新错 ${step.regressions.length} · 重试建议新增 ${step.new_retries.length}，撤回 ${step.withdrawn_retries.length}`,
        `Corrected ${step.corrections.length} · New errors ${step.regressions.length} · Retry proposals added ${step.new_retries.length} · Withdrawn ${step.withdrawn_retries.length}`)}</p>
    </div>
    {refundOrder && step.new_retries.length > 0 && <div className="rf-new" role="group" aria-label={l("新增重试建议", "New retry proposals")}>
      <strong>{l("新增重试建议", "New retry proposals")}</strong>
      {rows.map(({ question: q }, i) => step.new_retries.includes(q.id) &&
        <button key={q.id} type="button" aria-pressed={index === i} onClick={() => pick(q.id)}>{number(i)}</button>)}
    </div>}
    {steps.length > 1 && <div className="dv-follow">
      <span role="status">{picked
        ? l(`跟踪${number(index)}`, `Following · ${refundOrder ? number(index) : index + 1}`)
        : l(`阶段重点 · ${number(index)}`, `Priority · ${refundOrder ? number(index) : index + 1}`)}</span>
      <button type="button" id="dv-priority" onClick={() => pick(picked ? undefined : question.id)}>
        {picked ? l("返回阶段重点", "Use priority") : l("跨阶段跟踪本题", "Follow case")}</button>
    </div>}
    <div className="dv-panel">
      <nav ref={navigator} className="dv-cases" aria-label={l("逐笔查看", "Inspect a case")}>
        {rows.map(({ question: q, suggestions: choices }, i) => {
          const retry = step.new_retries.includes(q.id);
          const issue = choices[stage + 1].finding !== "MATCH";
          const label = change(step, q.id, l);
          const flag = retry ? l("新增重试建议", "New retry proposal") : label;
          return <button type="button" data-issue={issue} data-retry={retry} key={q.id}
            aria-label={`${i + 1} · ${title(q)} · ${flag}`} aria-pressed={i === index}
            onClick={() => pick(q.id)}>
            <b>{i + 1}</b><span>{title(q)}</span><strong>{flag}</strong>
            <small aria-hidden="true">{issue ? "!" : "✓"}</small>
          </button>;
        })}
      </nav>
      <article className="dv-case" aria-live="polite" aria-atomic="true" data-case={question.id}>
        <header>
          <h3>{number(index)} · {title(question)}</h3>
          <span data-issue={Boolean(reason)}>{change(step, question.id, l)}</span>
        </header>
        <p className="dv-facts"><b>{l("当时", "At decision time")}</b> · {observation(question)}</p>
        <dl aria-label={l("各版建议，按提交顺序", "Suggestions in supplied version order")}>
          {results.map(({ role }, i) => {
            const suggestion = suggestions[i];
            return <div key={role} data-issue={suggestion.finding !== "MATCH"} data-current={i === stage + 1}>
              <dt>{roleTitle(role, l)}
                {row.firstChange === role && <small className="dv-first">{l("首次变化", "First change")}</small>}
              </dt>
              <dd>{option(question, suggestion.advice)}</dd>
            </div>;
          })}
        </dl>
        {!row.firstChange && <p className="dv-same">{l("各版对本题的建议相同。", "Same suggestion in every version.")}</p>}
        <div className="dv-supported">
          <strong>{l("按证据应当", "Evidence supports")} · {option(question, supported)}</strong>
          {reason && <p>{roleTitle(step.after, l)} · {reason}</p>}
        </div>
        {trace ? <TraceDetails key={question.id} item={trace.cases[index]} l={l} versions /> : <code>ID {question.id}</code>}
        {locate && <button type="button" id="dv-event" onClick={() => locate(index + 1)}>
          {l(`查原第 ${index + 1} 笔事件`, `Inspect original request ${index + 1}`)}</button>}
      </article>
    </div>
    <footer>
      <p>{sample ? l("这是同一工作流的三次固定策略试验，前两版故意保留错误。没有调用模型。",
        "Three recorded runs of one workflow. The first two include deliberate mistakes. No model calls.") :
        l("顺序由提交者指定。无法从文件证明作者或实际运行时间。",
          "Roles are supplied by the sender. Files cannot prove authorship or execution times.")}
        {" "}{l("只核对建议，没有执行或授权写入。", "Suggestions only. No writes made or authorized.")}</p>
      {refundOrder && <>
        <RefundBaseline key={"save-" + replies.map(r => r.pin).join(":")} comparison={comparison} l={l} />
        <RefundRegression key={replies.map(r => r.pin).join(":")} input={input} history={comparison} l={l}
          labels={results.map(r => roleTitle(r.role, l))} number={number} locate={locate} />
      </>}
      {trace && <TraceSummary trace={trace} l={l} />}
      {trace && <DecisionExport key={replies.map(r => r.pin).join(":")} kind="versions" input={input} replies={replies} l={l} />}
      <details className="dv-originals">
        <summary>{l("查看指纹，下载原答卷", "Fingerprints and original answers")}</summary>
        <code>{refundOrder === "original" ? l("私有索引", "Private index") : l("题面", "Handout")} SHA-256 {input.pin}</code>
        {results.map(({ role, reply }, i) => <div key={role}>
          <button type="button" id={"dv-save-" + role} onClick={() =>
            downloadEvidence(reply.file, role + "-" + reply.pin.slice(0, 12) + ".json")}>
            {l("下载", "Download")} · {roleTitle(role, l)}</button>
          {sample && <code>{sampleStrategies[i]}</code>}
          <code>SHA-256 {reply.pin}</code>
        </div>)}
      </details>
    </footer>
  </section>;
}

function RefundBaseline({ comparison, l }: { comparison: ReturnType<typeof compareVersions>; l: Label }) {
  const { outcome, check } = useFileCheck<Awaited<ReturnType<typeof refundVersionFile>>>();
  return <div className="rf-baseline">
    <strong>{l("留给下次回归检查", "Save for the next regression check")}</strong>
    <p>{l("核对单包含全部阶段。请另存原答卷、指纹和维护者的参考文件。用 peer_risk.py 的 --check-versions 复算，加 --current 检查新答卷。",
      "The record covers all stages. Keep the original replies, digests and host reference separately. Recompute with peer_risk.py --check-versions and add --current for a new reply.")}</p>
    {outcome.status === "ready" ? <>
      <button type="button" id="rf-save-versions" onClick={() =>
        downloadEvidence(outcome.data.file, "versions-" + outcome.data.pin.slice(0, 12) + ".json")}>
        {l("下载核对单", "Download comparison")}</button>
      <code id="rf-versions-pin">{outcome.data.pin}</code>
    </> : <button type="button" id="rf-prepare-versions" disabled={outcome.status === "busy"}
      onClick={() => void check(() => refundVersionFile(comparison))}>
      {l("生成改版核对单", "Prepare comparison")}</button>}
    {outcome.status === "error" && <p role="alert">{l("无法生成核对单。", "Could not prepare the comparison.")}</p>}
  </div>;
}
