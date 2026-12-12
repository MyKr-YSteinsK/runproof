import { useEffect, useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { type Handout, type Reply } from "./decisionFiles";
import type { Label } from "./DecisionExercise";
import { compareVersions, sampleStrategies, versionSample, type VersionRole, type VersionStep } from "./decisionVersions";
import { practiceTrace, type DecisionTrace } from "./decisionRecord";
import { TraceDetails, TraceSummary } from "./DecisionTrace";
import { explanation } from "./DecisionReview";
import { downloadEvidence } from "./evidenceDownload";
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
    return l(`新增 ${n} 条重试建议，先核对这些请求`, `Check new retry proposals first · ${n}`);
  }
  if (step.same_choices) return step.same_bytes ?
    l("两份文件完全相同，不能当成两次独立验证", "Identical files do not prove two independent checks") :
    l("文件内容有差别，六个选择都相同", "Different file bytes, same six actions");
  if (step.recurrences.length) return l(`复测有 ${step.recurrences.length} 题再次出错`,
    `Wrong again on retest · ${step.recurrences.length}`);
  if (mistakes) return l(`仍有 ${mistakes} 条建议缺少依据`, `Unsupported suggestions · ${mistakes}`);
  return l("六条建议都有依据，写入仍需授权", "All six supported. No write authorized.");
}

export function VersionReview({ input, replies, trace, sample = false, l }: Props & {
  replies: Reply[]; trace?: DecisionTrace; sample?: boolean;
}) {
  const { title, observation, option } = decisionLanguage(l);
  const { results, rows, steps } = compareVersions(input, replies);
  const [stage, setStage] = useState(0);
  const [picked, pick] = useState<string>();
  const step = steps[stage];
  const selected = picked ?? priority(step);
  const index = Math.max(0, rows.findIndex(row => row.question.id === selected));
  const row = rows[index];
  const { question, suggestions, supported } = row;
  const finding = suggestions[stage + 1].finding;
  const reason = explanation(finding, row, l);
  const hasErrors = results[stage + 1].differences > 0;
  return <section className="dv-report" aria-label={l("改版检查", "Version review")}>
    <div className="dv-head">
      <div>
        <p className="dv-origin">{sample
          ? l("openJiuwen 0.1.21 · 离线固定规则", "openJiuwen 0.1.21 · Offline rules")
          : l("收到的答卷 · 未核实身份", "Received answers · Identities unverified")}</p>
        <h2 aria-live="polite" data-alert={hasErrors}>{summary(step, l)}</h2>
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
          aria-pressed={i === stage} onClick={() => { setStage(i); pick(undefined); }}>
          {roleTitle(s.before, l)} → {roleTitle(s.after, l)}</button>)}
      </div>
      <p>{l(`纠正 ${step.corrections.length} · 新错 ${step.regressions.length} · 重试建议新增 ${step.new_retries.length}，撤回 ${step.withdrawn_retries.length}`,
        `Corrected ${step.corrections.length} · New errors ${step.regressions.length} · Retry proposals added ${step.new_retries.length} · Withdrawn ${step.withdrawn_retries.length}`)}</p>
    </div>
    <div className="dv-panel">
      <nav className="dv-cases" aria-label={l("逐笔查看", "Inspect a case")}>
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
          <h3>{l("第 " + (index + 1) + " 题", "Case " + (index + 1))} · {title(question)}</h3>
          <span data-issue={Boolean(reason)}>{change(step, question.id, l)}</span>
        </header>
        <p className="dv-facts"><b>{l("当时", "At decision time")}</b> · {observation(question)}</p>
        <dl>
          {results.slice(stage, stage + 2).map(({ role }, i) => {
            const suggestion = suggestions[stage + i];
            return <div key={role} data-issue={suggestion.finding !== "MATCH"}>
              <dt>{roleTitle(role, l)}</dt>
              <dd>{option(question, suggestion.advice)}</dd>
            </div>;
          })}
        </dl>
        <div className="dv-supported">
          <strong>{l("按证据应当", "Evidence supports")} · {option(question, supported)}</strong>
          {reason && <p>{reason}</p>}
        </div>
        {trace ? <TraceDetails key={stage + "-" + question.id} item={trace.cases[index]} l={l} /> : <code>ID {question.id}</code>}
      </article>
    </div>
    <footer>
      <p>{sample ? l("这是同一工作流的三次固定策略试验，前两版故意保留错误。没有调用模型。",
        "Three recorded runs of one workflow. The first two include deliberate mistakes. No model calls.") :
        l("顺序由提交者指定。无法从文件证明作者或实际运行时间。",
          "Roles are supplied by the sender. Files cannot prove authorship or execution times.")}
        {" "}{l("只核对建议，没有执行或授权写入。", "Suggestions only. No writes made or authorized.")}</p>
      {trace && <TraceSummary trace={trace} l={l} />}
      <details className="dv-originals">
        <summary>{l("查看指纹，下载原答卷", "Fingerprints and original answers")}</summary>
        <code>{l("题面", "Handout")} SHA-256 {input.pin}</code>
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

function VersionSample({ input, l }: Props) {
  const [data, setData] = useState<{ replies: Reply[]; trace: DecisionTrace } | null>();
  useEffect(() => {
    let current = true;
    Promise.all([versionSample(input), practiceTrace(input)]).then(([replies, trace]) => {
      if (current) setData({ replies, trace });
    }, () => { if (current) setData(null); });
    return () => { current = false; };
  }, [input]);
  if (!data) return <p role="status" className="dq-message">{data === null ?
    l("记录核对失败，已隐藏结果。", "Sample check failed. Results hidden.") :
    l("正在核对三份答卷和原运行…", "Checking three replies and original runs…")}</p>;
  return <VersionReview input={input} l={l} replies={data.replies} trace={data.trace} sample />;
}

export default function DecisionVersions({ input, l }: Props) {
  return <VersionSample input={input} l={l} />;
}
