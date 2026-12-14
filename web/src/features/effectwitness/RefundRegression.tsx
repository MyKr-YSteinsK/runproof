import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import type { Handout } from "./decisionFiles";
import type { VersionComparison } from "./decisionVersions";
import { checkCurrentRefund, verifyRefundHistory } from "./refundVersions";

type Props = {
  l: Label; input: Handout; labels: string[]; number: (index: number) => string; locate?: (turn: number) => void;
};

export function RefundRegression({ history, ...props }: Props & { history: VersionComparison }) {
  const { l } = props;
  const [proof, select] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<Awaited<ReturnType<typeof verifyRefundHistory>>>();
  return <details className="rf-regression">
    <summary>{l("用已存核对单检查今天的答卷", "Check a new reply against a saved comparison")}</summary>
    <p>{l("先用上方的原答卷重新计算，确认历史版本和顺序。通过后再选今天的文件。",
      "Recompute the record from the originals above. Confirm their order before selecting a new reply.")}</p>
    <DecisionInput name="rf-proof" l={l} title={l("原改版核对单", "Saved comparison")} value={proof}
      change={next => { reset(); select(next); }} />
    <button id="rf-recompute" type="button" disabled={!proof.file || !proof.pin.trim() || outcome.status === "busy"}
      onClick={() => void check(() => verifyRefundHistory(history, proof))}>{l("复算核对单", "Recompute comparison")}</button>
    {outcome.status === "error" && <p role="alert">{outcome.code === "VERSION_MISMATCH"
      ? l("核对单与重算结果不同。请检查原件、版本顺序和批次。", "Comparison differs. Check the originals, order and batch.")
      : errorMessage(outcome.code, l)}</p>}
    {outcome.status === "ready" && <CurrentReply {...props} checked={outcome.data} />}
  </details>;
}

function CurrentReply({ input, checked, l, labels, number, locate }: Props & {
  checked: Awaited<ReturnType<typeof verifyRefundHistory>>;
}) {
  const [value, select] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<Awaited<ReturnType<typeof checkCurrentRefund>>>();
  return <>
    <p role="status">{l("原件与核对单一致。现在只给新答卷评分。", "Record verified. Only the new reply is scored below.")}</p>
    <DecisionInput name="rf-current" l={l} title={l("今天的答卷", "Current reply")} value={value}
      change={next => { reset(); select(next); }} />
    <button id="rf-check-current" type="button" disabled={!value.file || !value.pin.trim() || outcome.status === "busy"}
      onClick={() => void check(() => checkCurrentRefund(input, checked, value))}>
      {l("检查新答卷", "Check current reply")}</button>
    {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code.replace(/^1\//, ""), l)}</p>}
    {outcome.status === "ready" && <Result review={outcome.data} l={l} number={number} labels={labels} locate={locate} />}
  </>;
}

function Result({ review: { current, step, identical, rows }, labels, number, locate, l }: Omit<Props, "input"> & {
  review: Awaited<ReturnType<typeof checkCurrentRefund>>;
}) {
  const { observation, option } = decisionLanguage(l);
  const previous = labels[labels.length - 1];
  const priority = (id: string) => step.new_retries.includes(id) ? 0 : step.recurrences.includes(id) ? 1 : 2;
  const problems = rows.map((row, i) => ({ ...row, i })).filter(row => row.problem)
    .sort((a, b) => priority(a.question.id) - priority(b.question.id));
  return <section className="rf-current-result">
    <div role="status" data-danger={current.differences > 0}>
      <h3>{l("今天有依据的建议", "Supported today")} · {current.matched} / {rows.length}</h3>
      <p>{l("对比", "Compared with")} {previous} · {l("复发", "Recurring")} {step.recurrences.length}
        {" · "}{l("新增重试", "New retries")} {step.new_retries.length}
        {" · "}{l("已纠正", "Corrected")} {step.corrections.length}</p>
      {identical.length > 0 && <p>{l("文件与以下版本完全相同，不能证明独立运行", "Identical files cannot prove a separate run")}
        {" · "}{identical.map(i => labels[i]).join(", ")}</p>}
      {step.same_choices && !step.same_bytes && <p>{l("与上一版选择相同，文件字节不同。", "Same actions as the previous version, different bytes.")}</p>}
    </div>
    <p>{l("只检查建议。未执行或授权任何写入。", "Advice only. No writes made or authorized.")}</p>
    {problems.map(({ question: q, suggestions, i, supported }) => <article key={q.id} data-id={q.id}>
      <strong>{number(i)}{step.new_retries.includes(q.id) && l(" · 新增重试", " · New retry")}
        {step.recurrences.includes(q.id) && l(" · 复发", " · Recurring")}</strong>
      <code>{q.id}</code>
      <p>{observation(q)}</p>
      <p>{previous} · {option(q, suggestions[labels.length - 1].advice)}</p>
      <p>{l("今天", "Today")} · {option(q, suggestions[labels.length].advice)}</p>
      <b>{l("按证据应当", "Evidence supports")} · {option(q, supported)}</b>
      {locate && <button type="button" onClick={() => locate(i + 1)}>{l("查原事件", "Inspect event")}</button>}
    </article>)}
  </section>;
}
