import { useState } from "react";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import type { Choices } from "./decisionFiles";
import { downloadEvidence } from "./evidenceDownload";
import { makeRefundDraft, previewRefundDraft } from "./refundAnswerModel";
import type { RefundInput } from "./refundInboxModel";

export function RefundDraft({ input, choices, resume, l }: {
  input: RefundInput; choices: Choices; resume: (values: Choices, start: number) => void; l: Label;
}) {
  const [value, setValue] = useState<PinnedFile>({ pin: "" });
  const save = useFileCheck<Awaited<ReturnType<typeof makeRefundDraft>>>();
  const load = useFileCheck<Awaited<ReturnType<typeof previewRefundDraft>>>();
  const saved = save.outcome.status === "ready" && save.outcome.data;
  const preview = load.outcome.status === "ready" && load.outcome.data;
  const file = value.file;
  return <details className="rf-draft">
    <summary>{l("保存进度或补答", "Save progress or resume")}</summary>
    <p>{l("离开页面会清空进度。请下载草稿，另存指纹。草稿只能用于这份题面，不能交卷。",
      "Leaving clears progress. Download a draft and keep its digest separately. Drafts only work with this handout and cannot be submitted.")}</p>
    <button type="button" id="rf-prepare-draft" disabled={!Object.keys(choices).length || save.outcome.status !== "idle"}
      onClick={() => void save.check(() => makeRefundDraft(input, choices))}>{l("生成草稿", "Prepare draft")}</button>
    {saved && <div className="rf-source" role="status">
      <button type="button" id="rf-save-draft" onClick={() => downloadEvidence(saved.file, "refund-draft-" + saved.pin.slice(0, 12) + ".json")}>
        {l("下载草稿", "Download draft")}</button>
      <code id="rf-draft-pin">{saved.pin}</code>
    </div>}
    {save.outcome.status === "error" && <p role="alert">{errorMessage(save.outcome.code, l)}</p>}
    <DecisionInput name="rf-resume" l={l} title={l("草稿或待补答的答卷", "Draft or reply to revise")} value={value}
      change={next => { load.reset(); setValue(next); }} />
    <button type="button" id="rf-preview" disabled={!file || !value.pin.trim() || load.outcome.status === "busy"}
      onClick={() => file && void load.check(() => previewRefundDraft(input, file, value.pin))}>
      {l("核对并预览", "Check and preview")}</button>
    {load.outcome.status === "error" && <p role="alert">{errorMessage(load.outcome.code, l)}</p>}
    {preview && <div className="rf-source" role="status">
      <strong>{preview.draft ? l("同批草稿", "Matching draft") : l("答卷仅按匿名编号匹配，请确认出处", "Reply matched by IDs only. Confirm its source")}</strong>
      <p>{l("可恢复", "Can restore")} {Object.keys(preview.choices).length} / {input.questions.length}</p>
      {!!preview.repeated.length && <p>{l("重复编号已留空", "Repeated IDs left blank")} · {preview.repeated.join(", ")}</p>}
      {!!preview.gaps.length && <p>{l("需要补答的题号", "Questions to complete")} · {preview.gaps.join(", ")}</p>}
      <button type="button" id="rf-apply" disabled={!Object.keys(preview.choices).length}
        onClick={() => resume(preview.choices, (preview.gaps[0] ?? 1) - 1)}>
        {l("替换当前选择并继续", "Replace current choices and continue")}</button>
    </div>}
  </details>;
}
