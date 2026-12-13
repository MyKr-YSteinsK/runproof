import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { actions, makeReply, type Choices, type Handout, type RepairableReply, type Reply } from "./decisionFiles";
import { useFileCheck } from "./DecisionInput";
import type { Label } from "./DecisionExercise";
import { downloadEvidence } from "./evidenceDownload";

type Props = { input: Handout; draft: RepairableReply; position: string; l: Label };

export function ReplyRepair({ input, draft, position, l }: Props) {
  const { title, observation, option } = decisionLanguage(l);
  const [choices, setChoices] = useState<Choices>(draft.kept);
  const { check, outcome, reset } = useFileCheck<Reply>();
  const todo = draft.gaps.filter(gap => !choices[input.questions[gap.index].id]).length;
  const busy = outcome.status === "busy";
  return <section className="dq-repair" aria-labelledby="dq-fix-heading">
    <h3 id="dq-fix-heading" role="alert">
      {l(`答卷 ${position} · ${draft.gaps.length} 题待补正`,
        `Reply ${position} rejected · Check ${draft.gaps.length} of 6 answers`)}
    </h3>
    <p>{l("保留单次有效选择。请重新选择下列动作，另存为你的修订版。原件不变，这里不评分。",
      "Unambiguous choices are kept. Choose the remaining actions to save your own revision. The original stays unchanged. No grading here.")}</p>
    <details><summary>{l("查看保留的选择与原件指纹", "Kept choices and original digest")}</summary>
      <code>SHA-256 {draft.pin}</code>
      {input.questions.map((q, i) => draft.kept[q.id] &&
        <p key={q.id}>{i + 1} · {title(q)} · {option(q, draft.kept[q.id]!)}</p>)}
    </details>
    {draft.gaps.map(({ index, rows }) => {
      const q = input.questions[index];
      const issue = !rows.length ? l("漏答", "Missing") : rows.length > 1 ? l("重复", "Duplicate") : l("动作无效", "Invalid action");
      return <fieldset key={q.id} id={"dq-fix-" + (index + 1)}>
        <legend>{index + 1} · {title(q)} <span>{issue}</span></legend>
        <small>ID {q.id}{rows.length > 0 && <span>{l("答卷项 ", "Answer positions ") + rows.join(", ")}</span>}</small>
        <p>{observation(q)}</p>
        <div>{actions.map(action => <label key={action}>
          <input type="radio" name={"fix-" + q.id} value={action} checked={choices[q.id] === action}
            onChange={() => { reset(); setChoices({ ...choices, [q.id]: action }); }} />
          {option(q, action)}
        </label>)}</div>
      </fieldset>;
    })}
    <div className="dq-actions">
      <strong role="status">{todo ? l(`还有 ${todo} 题待选`, `${todo} remaining`) : l("六题已填齐", "All six filled")}</strong>
      {outcome.status !== "ready" && <button id="dq-prepare" type="button" className="dq-next" disabled={!!todo || busy}
        onClick={() => void check(() => makeReply(input, choices))}>
        {l("生成修订副本", "Prepare revision")}</button>}
    </div>
    {outcome.status === "error" && <p role="alert">{l("生成失败，请重试。", "Could not prepare the revision. Try again.")}</p>}
    {outcome.status === "ready" && <div className="dq-revised" role="status">
      <strong>{l("你的修订版 · 未评分", "Your revision · Not graded")}</strong>
      <code>SHA-256 {outcome.data.pin}</code>
      <p>{l("交回时请注明人工修订，并另行传递新指纹。要复核，请在上方选择新文件并填写新指纹。",
        "Identify this as a manual revision and share its new digest separately. To check it, select the new file and digest above.")}</p>
      <button id="dq-revised" type="button" className="dq-next" onClick={() =>
        downloadEvidence(outcome.data.file, "revised-" + outcome.data.pin.slice(0, 12) + ".json")}>
        {l("下载修订答卷", "Download revised reply")}</button>
    </div>}
  </section>;
}
