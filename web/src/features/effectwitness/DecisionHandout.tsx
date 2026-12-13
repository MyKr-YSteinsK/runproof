import { useState } from "react";
import { openHandout, practicePin, type Handout } from "./decisionFiles";
import { openAssignment } from "./decisionTask";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";

type Props = { input: Handout; apply: (next: Handout) => void; cancel: () => void; l: Label };

export function DecisionHandout({ input, apply, cancel, l }: Props) {
  const [value, setValue] = useState<PinnedFile>({ pin: "" });
  const { reset, outcome, check } = useFileCheck<Handout>();
  const loading = outcome.status === "busy";
  const preview = outcome.status === "ready" && outcome.data;
  return <section className="dq-handout" id="dq-handout">
    <h2>{l("核对另一套题", "Check another handout")}</h2>
    <p>{l("选择 questions.json 或 agent-task.json，填写对应文件的独立指纹。先检查，再决定是否替换。切换会清空当前作答和核对结果。",
      "Use questions.json or agent-task.json with its separately received digest. Check it before switching. Switching clears the current draft and review.")}</p>
    <code>{l("当前", "Current")} SHA-256 {input.pin}</code>
    <DecisionInput name="dq-new" title={l("收到的题面", "Received handout")} l={l} value={value}
      change={next => { reset(); setValue(next); }} />
    <div className="dq-handout-actions">
      <button id="dq-check" type="button" disabled={loading || !value.file || !value.pin.trim()}
        onClick={() => { if (value.file) void check(() => openAssignment(value.file!, value.pin)); }}>
        {l("核对文件", "Check file")}</button>
      {input.pin !== practicePin && <button id="dq-original" type="button" disabled={loading} onClick={() => void check(() => openHandout())}>
        {l("取回内置样本", "Load built-in sample")}</button>}
      <button type="button" onClick={cancel}>{l("保留当前题面", "Keep current handout")}</button>
    </div>
    {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code, l)}</p>}
    {loading && <p role="status">{l("正在核对…", "Checking…")}</p>}
    {preview && (preview.pin === input.pin
      ? <p role="status">{l("与当前题面相同，作答已保留。", "Same handout. Your draft is unchanged.")}</p>
      : <div className="dq-preview">
        <strong>{preview.pin === practicePin ? l("内置样本", "Built-in sample") : l("外部六题 · 指纹与格式相符", "External handout · fingerprint and format match")}</strong>
        <code>SHA-256 {preview.pin}</code>
        <button className="dq-next" type="button" id="dq-apply" onClick={() => apply(preview)}>
          {l("切换并清空当前作答", "Switch and clear current answers")}</button>
      </div>)}
  </section>;
}
