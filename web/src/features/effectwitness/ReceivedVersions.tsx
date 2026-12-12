import { useState, type FormEvent } from "react";
import type { Label } from "./DecisionExercise";
import { openReply, type Handout, type Reply } from "./decisionFiles";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { useTrace } from "./DecisionTrace";
import { VersionReview } from "./VersionReview";

type Props = { input: Handout; l: Label; replies: Reply[] };

// Mounted only after the received page has been reconstructed and compared in full.
export default function ReceivedVersions({ input, l, replies }: Props) {
  const trace = useTrace(input);
  const [extra, setExtra] = useState<PinnedFile>();
  const { outcome, check, reset } = useFileCheck<Reply>();
  const busy = outcome.status === "busy";
  const ready = outcome.status === "ready";
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!extra?.file || busy) return;
    const { file, pin } = extra;
    void check(() => openReply(input, file, pin));
  }

  if (!trace) return <p role="status">{trace === null ?
    l("样本核对失败，已隐藏结果。", "Sample check failed. Results hidden.") :
    l("正在核对样本…", "Checking sample…")}</p>;
  return <>
    {replies.length === 2 && (extra ? <form onSubmit={submit} className="dv-append">
      <DecisionInput name="dv-extra" title={l("同一题面的复测答卷", "Retest for the same handout")}
        l={l} value={extra} change={value => { reset(); setExtra(value); }} />
      <div className="dv-intro">
        <button type="submit" className="dq-next" id="dv-append" disabled={!extra.file || !extra.pin.trim() || busy || ready}>
          {busy ? l("正在核对…", "Checking…") : l("核对并加入复测", "Check and add retest")}</button>
        <button type="button" id="dv-cancel" onClick={() => { reset(); setExtra(undefined); }}>
          {l("返回原两版", "Back to original pair")}</button>
      </div>
      {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code, l)}</p>}
      {ready && <p role="status">{l("已加入复测。下方可另存三版报告，原文件保持不变。",
        "Retest added. Save the three-version report below. The original file is unchanged.")}</p>}
    </form> : <button type="button" className="dq-next" id="dv-add" onClick={() => setExtra({ pin: "" })}>
      {l("补一份复测答卷", "Add a retest reply")}</button>)}
    {(!extra || ready) && <VersionReview input={input} l={l} trace={trace} showRetest={ready}
      key={ready ? "extended" : "original"} replies={ready ? [...replies, outcome.data] : replies} />}
  </>;
}
