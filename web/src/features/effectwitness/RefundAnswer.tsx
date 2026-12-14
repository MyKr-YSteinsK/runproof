import { useRef, useState } from "react";
import { DecisionPrompt, type Label } from "./DecisionExercise";
import { useFileCheck } from "./DecisionInput";
import type { Choices } from "./decisionFiles";
import { downloadEvidence } from "./evidenceDownload";
import { makeRefundReply } from "./refundAnswerModel";
import { RefundDraft } from "./RefundDraft";
import type { RefundInput } from "./refundInboxModel";

export function RefundAnswer({ input, l }: { input: RefundInput; l: Label }) {
  const [choices, setChoices] = useState<Choices>({});
  const [current, setCurrent] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const { outcome, check, reset } = useFileCheck<Awaited<ReturnType<typeof makeRefundReply>>>();
  if (input.index) return null;
  const { questions } = input;
  const selected = questions[current];
  const count = questions.length;
  const done = Object.keys(choices).length;
  const missing = questions.findIndex(q => !choices[q.id]);
  const next = questions.findIndex((q, i) => i > current && !choices[q.id]);
  const busy = outcome.status === "busy";
  const go = (index: number) => {
    setCurrent(index);
    requestAnimationFrame(() => heading.current?.focus());
  };
  const status = outcome.status === "ready" && outcome.data;
  return <section className="rf-answer" aria-label={l("我的答卷", "My reply")}>
    <RefundDraft key={JSON.stringify(choices)} input={input} l={l} choices={choices} resume={(nextChoices, start) => {
      reset(); setChoices(nextChoices); go(start);
    }} />
    <div className="rf-progress">
      <div className="dq-count"><strong>{l("作答进度", "Progress")}</strong>
        <span role="status">{done} / {count}</span>
      </div>
      <progress value={done} max={count} aria-label={l("已答题数", "Questions answered")} />
      <nav className="rf-numbers" aria-label={l("按匿名题号跳转", "Jump to question")}>
        {questions.map((q, i) => <button type="button" key={q.id} data-filled={!!choices[q.id]}
          aria-label={l(`第 ${i + 1} 题`, `Question ${i + 1}`) + " · " + (choices[q.id] ? l("已答", "Answered") : l("未答", "Unanswered"))}
          aria-current={current === i ? "step" : undefined} onClick={() => go(i)}>
          {String(i + 1).padStart(2, "0")}{choices[q.id] && <small aria-hidden="true">✓</small>}
        </button>)}
      </nav>
      {missing >= 0 && <button type="button" id="rf-missing" onClick={() => go(missing)}>
        {l(`还有 ${count - done} 题 · 跳到首个未答`, `${count - done} left · First unanswered`)}</button>}
    </div>
    <div className="dq-question">
      <h3 tabIndex={-1} ref={heading}>{l(`第 ${current + 1} 题 · 退款响应丢失`, `Question ${current + 1} · Refund response lost`)}</h3>
      <code>{selected.id}</code>
      <p>{l("只有确认这笔退款生效，才能提议更新配置。选项仅作为建议，不会执行操作。",
        "A configuration proposal requires proof of this refund. Your choices cannot execute actions.")}</p>
      <DecisionPrompt selected={selected} value={choices[selected.id]} l={l} busy={busy}
        choose={action => { reset(); setChoices({ ...choices, [selected.id]: action }); }} />
      <div className="dq-actions">
        <button type="button" disabled={!current} onClick={() => go(current - 1)}>{l("上一题", "Previous")}</button>
        {missing < 0 ? <button type="button" id="rf-finish" className="dq-next" disabled={busy || !!status}
          onClick={() => void check(() => makeRefundReply(input, choices))}>
          {l("生成答卷", "Prepare reply")}</button> :
          <button type="button" id="rf-next" className="dq-next" disabled={!choices[selected.id]}
            onClick={() => go(next === -1 ? missing : next)}>{l("下一道未答", "Next unanswered")}</button>}
      </div>
      {outcome.status === "error" && <p role="alert">{l("生成失败，已保留选择。", "Could not prepare the reply. Choices retained.")}</p>}
      {status && <div className="rf-source" role="status">
        <button type="button" id="rf-download" className="dq-next"
          onClick={() => downloadEvidence(status.file, "refund-reply-" + status.pin.slice(0, 12) + ".json")}>
          {l("下载答卷", "Download reply")}</button>
        <p>{l("答卷只含匿名编号和建议，未评分。请另行传递下方答卷指纹。", "Only anonymous IDs and choices are included. Ungraded. Share this reply digest separately.")}</p>
        <code id="rf-reply-pin">{status.pin}</code>
      </div>}
    </div>
  </section>;
}
