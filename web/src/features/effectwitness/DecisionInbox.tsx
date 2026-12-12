import { useState, type FormEvent } from "react";
import type { Label } from "./DecisionExercise";
import { openReply, type Handout, type Reply } from "./decisionFiles";
import { reviewDecisions } from "./decisionAssessment";
import { DecisionReview } from "./DecisionReview";
import { useTrace } from "./DecisionTrace";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";

type Props = { input: Handout; l: Label };

function Received({ input, l, replies }: Props & { replies: Reply[] }) {
  const trace = useTrace(input);
  return <DecisionReview input={input} review={reviewDecisions(input, replies)}
    labels={replies.map((_, i) => l("收到的答卷 ", "Received reply ") + (i + 1))} l={l} trace={trace} />;
}

export function DecisionInbox({ input, l }: Props) {
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }]);
  const { reset, check, outcome } = useFileCheck<Reply[]>();
  const pair = files.length === 2;
  const ready = files.every(f => f.file && f.pin.trim());
  const busy = outcome.status === "busy";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || busy) return;
    void check(async () => {
      const results: Reply[] = [];
      for (const [i, item] of files.entries()) {
        try {
          results.push(await openReply(input, item.file!, item.pin));
        } catch (error) {
          throw new Error(i + 1 + "/" + (error instanceof Error ? error.message : ""));
        }
      }
      return results;
    });
  };
  const [index, reason] = outcome.status === "error" ? outcome.code.split("/") : [];
  return <section className="dq-inbox">
    <h2>{l("核对收到的答卷", "Check received answers")}</h2>
    <p>{l("请从答题者单独取得每份答卷的指纹。文件在本页读取，不上传。核对无法证明是谁作答。",
      "Obtain each answer fingerprint separately. Files stay on this device. These checks cannot identify the respondent.")}</p>
    <details><summary>{l("当前题面", "Current handout")} · {input.pin.slice(0, 12)}…</summary>
      <code>SHA-256 {input.pin}</code></details>
    <form onSubmit={submit}>
      <div className="dq-filter" role="group" aria-label={l("答卷数量", "Reply count")}>
        {[1, 2].map(n => <button key={n} type="button" aria-pressed={files.length === n} onClick={() => {
          if (files.length === n) return;
          reset();
          setFiles(n === 1 ? [files[0]] : [files[0], { pin: "" }]);
        }}>{n === 1 ? l("单份核对", "One reply") : l("两份对照", "Compare two")}</button>)}
      </div>
      <div className="dq-inputs">
        {files.map((entry, i) => <DecisionInput key={i} l={l} name={"dq-reply-" + (i + 1)}
          value={entry} title={l("答卷 ", "Reply ") + (i + 1)} change={next => {
            reset();
            setFiles(current => current.map((value, j) => i === j ? next : value));
          }} />)}
      </div>
      <button type="submit" className="dq-next" disabled={!ready || busy} id="dq-receive">
        {busy ? l("正在核对…", "Checking…") : pair ? l("核对两份答卷", "Check both replies") : l("核对答卷", "Check reply")}</button>
      {outcome.status === "error" && <p role="alert">
        {l("答卷 ", "Reply ")}{index} · {errorMessage(reason, l)}</p>}
    </form>
    {outcome.status === "ready" && <Received input={input} l={l} replies={outcome.data} />}
  </section>;
}
