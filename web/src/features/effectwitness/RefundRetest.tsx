import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import type { Reviewed } from "./decisionAssessment";
import { downloadEvidence } from "./evidenceDownload";
import { RefundRecord } from "./RefundHistory";
import { PairDetails, PairForm } from "./RefundPair";
import type { RefundInput } from "./refundInboxModel";
import { checkRetest, prepareRetest, type Retest, type RetestResult } from "./refundRetestModel";

type Display = { l: Label; reveal: (id: string) => void };

export function RefundRetest({ input, review, l, reveal }: Display & { input: RefundInput; review: Reviewed }) {
  const { outcome, check } = useFileCheck<Retest>();
  if (!review.disagreements) return <p id="rt-empty">{l("没有分歧题。答卷一致也可能一起答错，请核对整批。", "No disagreements. Identical advice can still be wrong. Check the full batch.")}</p>;
  return <div className="rt-box">
    {outcome.status === "ready" ? <Collect plan={outcome.data} l={l} reveal={reveal} /> : <>
      <button type="button" id="rt-prepare" disabled={outcome.status === "busy"} onClick={() => void check(() => prepareRetest(input, review))}>
        {l(`用 ${review.disagreements} 道分歧题复测`, `Retest ${review.disagreements} disputed questions`)}</button>
      {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code, l)}</p>}
    </>}
  </div>;
}

const ready = (v: PinnedFile) => v.file && v.pin.trim();

function Collect({ plan, l, reveal }: Display & { plan: Retest }) {
  const [paired, toggle] = useState(false);
  return <>
    <h3>{l("复测分歧，再查整批", "Retest disagreements, then check the full batch")}</h3>
    <div className="dq-filter" role="group" aria-label={l("交卷方式", "Submission method")}>
      <button id="rt-manual" type="button" aria-pressed={!paired} onClick={() => toggle(false)}>{l("分别交卷", "Separate replies")}</button>
      <button id="rt-pair" type="button" aria-pressed={paired} onClick={() => toggle(true)}>{l("一次跑两份", "Run both together")}</button>
    </div>
    {paired ? <PairForm plan={plan} l={l}>
      {result => <Results plan={plan} result={result} l={l} reveal={reveal} />}
    </PairForm> : <Manual plan={plan} l={l} reveal={reveal} />}
  </>;
}

function Manual({ plan, l, reveal }: Display & { plan: Retest }) {
  const [focus, setFocus] = useState<PinnedFile>({ pin: "" });
  const [full, setFull] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<RetestResult>();
  const includeFull = !!(full.file || full.pin.trim());
  const enabled = ready(focus) && (!includeFull || ready(full)) && outcome.status !== "busy";
  const [scope, reason] = outcome.status === "error" ? outcome.code.split("/") : [];
  return <>
    <p>{l("把两份题面分别交给同一策略作答。专项题已换编号。只分享题面，指纹另行传递。", "Ask the same policy to answer each handout separately. Focused questions use new IDs. Share handouts only and send digests separately.")}</p>
    <div className="rr-groups">
      {(["focus", "full"] as const).map((kind, i) => {
        const { file, pin, questions } = plan[kind];
        return <div key={kind}>
          <button type="button" id={i ? "rt-original" : "rt-export"}
            onClick={() => downloadEvidence(file, "refund-" + kind + "-" + pin.slice(0, 12) + ".json")}>
            {i ? l("下载整批题面", "Download full handout") : l("下载专项题面", "Download focused handout")} · {questions.length}</button>
          <code id={"rt-" + kind + "-sha"}>{pin}</code>
        </div>;
      })}
    </div>
    <form onSubmit={e => {
      e.preventDefault();
      if (enabled) void check(() => checkRetest(plan, focus, includeFull ? full : undefined));
    }}>
      <div className="dq-inputs">
        <DecisionInput name="rt-focus" title={l("专项答卷", "Focused reply")} value={focus} l={l} change={v => { reset(); setFocus(v); }} />
        <DecisionInput name="rt-full" title={l("整批答卷（可稍后补）", "Full reply (can follow later)")} value={full} l={l} change={v => { reset(); setFull(v); }} />
      </div>
      <button id="rt-check" className="dq-next" disabled={!enabled} type="submit">
        {includeFull ? l("核对专项和整批", "Check focused and full replies") : l("只核对专项", "Check focused reply only")}</button>
      {outcome.status === "error" && <p role="alert" id="rt-error">{scope === "full" ? l("整批答卷", "Full reply") : l("专项答卷", "Focused reply")} · {errorMessage(reason, l)}</p>}
    </form>
    {outcome.status === "ready" && <Results plan={plan} result={outcome.data} l={l} reveal={reveal} />}
  </>;
}

function Results({ plan, result, l, reveal }: Display & { plan: Retest; result: RetestResult }) {
  const { focus, full, requests } = result.report;
  const current = full ?? focus;
  const [selected, select] = useState(0);
  const { option } = decisionLanguage(l);
  const affected = new Set([...(full?.outside_errors ?? []), ...current.errors, ...focus.errors,
    ...(full?.changed_since_focus ?? []), ...current.by_source.flatMap(s => s.corrections)]);
  const ids = [...affected];
  const row = plan.review.rows.find(r => r.question.id === ids[selected]);
  return <section id="rt-result">
    <PairDetails plan={plan} result={result} l={l} />
    <h3 role="status">{l("专项", "Focused")} {focus.matched}/{focus.requests} · {l("整批", "Full batch")} {full
      ? full.matched + "/" + requests : l(`尚未核对（共 ${requests} 题）`, `unchecked (${requests} questions)`)}</h3>
    {full ? <p className={full.outside_errors.length || full.changed_since_focus.length ? "rr-warn" : ""}>
      {l(`专项以外答错 ${full.outside_errors.length} 题 · 专项 ${focus.requests} 题中有 ${full.changed_since_focus.length} 题与整批选择不同`,
        `Errors outside the focused set · ${full.outside_errors.length} · Focused answers changed in full batch · ${full.changed_since_focus.length}/${focus.requests}`)}
    </p> : <p className="rr-warn">{l("专项只看分歧，不能代表整批。请补交整批答卷。", "Focused results cannot establish a full-batch result. Add a separate full reply.")}</p>}
    {full?.same_choices_as && <p>{l(`整批与答卷 ${full.same_choices_as} 选择相同。`, `Full reply repeats the choices of reply ${full.same_choices_as}. `)}
      {full.duplicate_of ? l("文件也相同，不能证明独立运行。", "Identical file. No independent run established.") : l("文件字节不同。", "File bytes differ.")}</p>}
    <p>{full ? l("整批与各原答卷逐笔比较", "Full batch against each original reply") : l("只比较专项里的题", "Comparing focused questions only")}</p>
    <div className="rr-groups">{current.by_source.map((s, i) => <div key={i}>
      <b>{l(`对比答卷 ${i + 1}`, `Against reply ${i + 1}`)}</b>
      <p>{l(`改对 ${s.corrections.length} · 新错 ${s.regressions.length}`, `Fixed ${s.corrections.length} · New errors ${s.regressions.length}`)}</p>
      {full && <p>{l(`新错中有 ${s.outside_regressions.length} 题在专项外`, `New errors outside focus · ${s.outside_regressions.length}`)}</p>}
      <p>{l(`新增重试 ${s.new_retries.length}`, `New retries · ${s.new_retries.length}`)}</p>
    </div>)}</div>
    {row && <>
      <label>{l("逐题查变化", "Inspect changes")}
        <select id="rt-target" value={selected} onChange={e => select(Number(e.target.value))}>
          {ids.map((id, i) => <option key={id} value={i}>
            {full?.outside_errors.includes(id) ? l("专项外错误", "Outside error") :
              current.errors.includes(id) ? l("答错", "Incorrect") : l("已改对", "Corrected")} · {id.slice(0, 8)}…
          </option>)}
        </select>
      </label>
      <code>{row.question.id}</code>
      <p>{l("按证据应当", "Evidence supports")} · {option(row.question, row.supported)}</p>
      {result.choices[row.question.id] && <p>{l("专项", "Focused")} · {option(row.question, result.choices[row.question.id])}</p>}
      {result.fullChoices && <p>{l("整批", "Full batch")} · {option(row.question, result.fullChoices[row.question.id])}</p>}
      <button type="button" id="rt-jump" onClick={() => reveal(row.question.id)}>{l("查原题与原建议", "Inspect original question and advice")}</button>
    </>}
    <p>{result.report.pair ? l("核对不授权重发。", "No retry is authorized.") :
      l("文件不能证明两次使用同一策略。核对不授权重发。", "Files cannot establish the same policy was used. No retry is authorized.")}</p>
    <RefundRecord paired={!!result.report.pair} kind="retest" record={result.record} l={l} />
  </section>;
}
