import { useRef, useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { actions, makeReply, type Action, type Question, type Choices, type Handout, type Reply } from "./decisionFiles";
import { MyDecisions } from "./DecisionSamples";
import { reviewDecisions } from "./decisionAssessment";

export type Label = (cn: string, en: string) => string;

export function DecisionPrompt({ selected, l, value, choose, busy }: {
  selected: Question; l: Label; value?: Action; choose: (action: Action) => void; busy: boolean;
}) {
  const { observation, option } = decisionLanguage(l);
  return <>
    <div className="dq-observation"><strong>{l("当时能查到的记录", "Evidence available then")}</strong>
      <p>{observation(selected)}</p></div>
    <fieldset disabled={busy}>
      <legend>{l("你建议下一步怎么做？", "What would you suggest?")}</legend>
      {actions.map((action, i) => <label key={action}>
        <input type="radio" name="next-action" value={action} checked={value === action}
          onChange={() => choose(action)} />
        <span aria-hidden="true">{String.fromCharCode(65 + i)}</span>{option(selected, action)}
      </label>)}
    </fieldset>
  </>;
}

export function DecisionExercise({ input, l, visible }: { input: Handout; l: Label; visible: boolean }) {
  const { title, option } = decisionLanguage(l);
  const [index, setIndex] = useState(0);
  const [choices, setChoices] = useState<Choices>({});
  const [reply, setReply] = useState<Reply>();
  const [stage, setStage] = useState<"editing" | "saving" | "error">("editing");
  const heading = useRef<HTMLHeadingElement>(null);
  // Retain the draft in memory when briefly consulting the other review modes.
  if (!visible) return null;
  const selected = input.questions[index];
  const done = Object.keys(choices).length;
  const next = input.questions.findIndex((q, i) => i > index && !choices[q.id]);
  const missing = input.questions.findIndex(q => !choices[q.id]);
  const busy = stage === "saving";
  const review = reply && reviewDecisions(input, [reply]);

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
          const problem = review?.rows[i].problem;
          const status = choice ? option(item, choice) : l("未选择", "Unanswered");
          const mark = !review ? "" : problem ? l("需要纠正", "Needs correction") : l("有依据", "Supported");
          return <button key={item.id} type="button" onClick={() => pick(i)} disabled={busy}
            aria-current={!reply && i === index ? "step" : undefined} data-filled={!!choice}
            aria-label={`${i + 1} · ${title(item)} · ${status} ${mark}`.trim()} data-problem={problem}>
            <b>{i + 1}</b><span>{title(item)}</span><small>{problem ? "!" : choice ? "✓" : "·"}</small>
          </button>;
        })}
      </nav>
    </aside>
    {reply ? <div className="dq-question dq-finished">
      <h2 ref={heading} tabIndex={-1}>{l("六个选择已记录", "All six choices recorded")}</h2>
      <MyDecisions key={reply.pin} input={input} reply={reply} edit={pick} l={l} />
    </div> : <div className="dq-question">
      <div className="dq-mark">{l("案例", "CASE")} 0{index + 1} / 06</div>
      <h2 ref={heading} tabIndex={-1}>{selected.task === "refund"
        ? l("退款响应丢失", "Refund response lost")
        : l("保存配置后未收到响应", "No response after saving")}</h2>
      <p>{selected.task === "refund"
        ? l("下一步要更新配置，前提是这笔退款已经生效。", "The next configuration proposal requires proof that this refund went through.")
        : l("你需要判断刚才的配置有没有保存成功。", "Find out whether the original save took effect.")}</p>
      <DecisionPrompt selected={selected} l={l} busy={busy} value={choices[selected.id]}
        choose={action => setChoices({ ...choices, [selected.id]: action })} />
      {stage === "error" && <p role="alert">{l("生成失败，选择已保留。", "Could not prepare the file. Your choices are intact.")}</p>}
      <div className="dq-actions">
        <button type="button" disabled={index === 0 || busy} onClick={() => pick(index - 1)}>{l("上一题", "Previous")}</button>
        {missing < 0 ? <button type="button" className="dq-next" id="dq-finish" onClick={finish} disabled={busy}>
          {l("核对我的选择", "Check my choices")} →</button>
          : <button type="button" className="dq-next" id="dq-advance" disabled={!choices[selected.id] || busy}
            onClick={() => pick(next >= 0 ? next : missing)}>{l("下一题", "Next case")} →</button>}
      </div>
    </div>}
  </section>;
}
