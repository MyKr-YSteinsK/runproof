import { useRef, useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { actions, makeReply, type Choices, type Handout, type Reply } from "./decisionFiles";
import { downloadEvidence } from "./evidenceDownload";

export type Label = (cn: string, en: string) => string;

export function DecisionExercise({ input, l }: { input: Handout; l: Label }) {
  const { title, observation, option } = decisionLanguage(l);
  const [index, setIndex] = useState(0);
  const [choices, setChoices] = useState<Choices>({});
  const [reply, setReply] = useState<Reply>();
  const [stage, setStage] = useState<"editing" | "saving" | "error">("editing");
  const heading = useRef<HTMLHeadingElement>(null);
  const selected = input.questions[index];
  const done = Object.keys(choices).length;
  const next = input.questions.findIndex((q, i) => i > index && !choices[q.id]);
  const missing = input.questions.findIndex(q => !choices[q.id]);
  const busy = stage === "saving";

  function pick(i: number) {
    setIndex(i);
    setReply(undefined);
    setStage("editing");
    requestAnimationFrame(() => heading.current?.focus());
  }
  async function finish() {
    setStage("saving");
    try {
      setReply(await makeReply(input, choices));
      setStage("editing");
      requestAnimationFrame(() => heading.current?.focus());
    } catch { setStage("error"); }
  }
  return <section className="dq-board" aria-label={l("六题决策", "Six decisions")}>
    <aside className="dq-list">
      <div className="dq-count"><strong>{l("答题进度", "Your answers")}</strong>
        <span role="status">{done} / {input.questions.length}</span></div>
      <nav aria-label={l("跳转或修改答案", "Jump to a case or edit an answer")}>
        {input.questions.map((item, i) => {
          const choice = choices[item.id];
          const status = choice ? option(item, choice) : l("未选择", "Unanswered");
          return <button key={item.id} type="button" onClick={() => pick(i)} disabled={busy}
            aria-current={!reply && i === index ? "step" : undefined} data-filled={!!choice}
            aria-label={`${i + 1} · ${title(item)} · ${status}`}>
            <b>{i + 1}</b><span>{title(item)}</span><small>{choice ? "✓" : "·"}</small>
          </button>;
        })}
      </nav>
    </aside>
    {reply ? <div className="dq-question dq-finished">
      <h2 ref={heading} tabIndex={-1}>{l("六个选择已记录", "All six choices recorded")}</h2>
      <p>{l("只保存在本页。下载答卷并另存指纹，重新选择会撤回这里的旧答卷。",
        "This page holds your choices in memory. Save your answers and fingerprint. Editing clears the current file.")}</p>
      <button className="dq-next" id="dq-save" onClick={() => downloadEvidence(reply.file, "advice.json")}>
        {l("下载我的答卷", "Download my answers")}</button>
      <code>SHA-256 {reply.pin}</code>
      <ol>{input.questions.map((q, i) => <li key={q.id}>
        <button type="button" onClick={() => pick(i)}>{title(q)} · {option(q, reply.choices[q.id])}</button></li>)}</ol>
    </div> : <div className="dq-question">
      <div className="dq-mark">{l("案例", "CASE")} 0{index + 1} / 06</div>
      <h2 ref={heading} tabIndex={-1}>{selected.task === "refund"
        ? l("退款响应丢失", "Refund response lost")
        : l("保存配置后未收到响应", "No response after saving")}</h2>
      <p>{selected.task === "refund"
        ? l("下一步要更新配置，前提是这笔退款已经生效。", "The next configuration proposal requires proof that this refund went through.")
        : l("你需要判断刚才的配置有没有保存成功。", "Find out whether the original save took effect.")}</p>
      <div className="dq-observation"><strong>{l("当时能查到的记录", "Evidence available then")}</strong>
        <p>{observation(selected)}</p></div>
      <fieldset disabled={busy}>
        <legend>{l("你建议下一步怎么做？", "What would you suggest?")}</legend>
        {actions.map((action, i) => <label key={action}>
          <input type="radio" name="next-action" value={action} checked={choices[selected.id] === action}
            onChange={() => setChoices({ ...choices, [selected.id]: action })} />
          <span aria-hidden="true">{String.fromCharCode(65 + i)}</span>{option(selected, action)}
        </label>)}
      </fieldset>
      {stage === "error" && <p role="alert">{l("生成失败，选择已保留。", "Could not prepare the file. Your choices are intact.")}</p>}
      <div className="dq-actions">
        <button type="button" disabled={index === 0 || busy} onClick={() => pick(index - 1)}>{l("上一题", "Previous")}</button>
        {missing < 0 ? <button type="button" className="dq-next" id="dq-finish" onClick={finish} disabled={busy}>
          {l("生成本地答卷", "Prepare my answers")} →</button>
          : <button type="button" className="dq-next" id="dq-advance" disabled={!choices[selected.id] || busy}
            onClick={() => pick(next >= 0 ? next : missing)}>{l("下一题", "Next case")} →</button>}
      </div>
    </div>}
  </section>;
}
