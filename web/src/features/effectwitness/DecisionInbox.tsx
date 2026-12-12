import { useState, type FormEvent } from "react";
import type { Label } from "./DecisionExercise";
import { openReview } from "./decisionVerdict";
import { openReply, practicePin, type Handout, type Reply } from "./decisionFiles";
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
  const [page, setPage] = useState(false);
  const pair = files.length === 2;
  const switchInput = (count: 1 | 2 | "page") => {
    if ((page ? "page" : files.length) === count) return;
    reset();
    const first = page || count === "page" ? { pin: "" } : files[0];
    setFiles(count === 2 ? [first, { pin: "" }] : [first]);
    setPage(count === "page");
  };
  const ready = files.every(f => f.file && f.pin.trim());
  const busy = outcome.status === "busy";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || busy) return;
    void check(async () => {
      if (page) return openReview(input, files[0].file!, files[0].pin);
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
        <button type="button" aria-pressed={!page && !pair} onClick={() => switchInput(1)}>{l("单份核对", "One reply")}</button>
        <button type="button" aria-pressed={pair} onClick={() => switchInput(2)}>{l("两份对照", "Compare two")}</button>
        {input.pin === practicePin && <button type="button" aria-pressed={page} onClick={() => switchInput("page")}>
          {l("核对复核页", "Check review page")}</button>}
      </div>
      {page && <p>{l("先不要打开收到的 HTML。这里只读文件字节，用内置样本重新生成并比较整页。独立复算仍需两组原件。",
        "Leave the received HTML closed. Compare its bytes with a reconstruction from the built-in sample. Independent verification still requires both original sources.")}</p>}
      <div className="dq-inputs">
        {files.map((entry, i) => <DecisionInput key={page ? "document" : i} l={l} page={page}
          name={page ? "dq-document" : "dq-reply-" + (i + 1)}
          value={entry} title={page ? l("复核页", "Review page") : l("答卷 ", "Reply ") + (i + 1)} change={next => {
            reset();
            setFiles(current => current.map((value, j) => i === j ? next : value));
          }} />)}
      </div>
      <button type="submit" className="dq-next" disabled={!ready || busy} id="dq-receive">
        {busy ? l("正在核对…", "Checking…") : page ? l("在本机重建并比对", "Rebuild and compare locally")
          : pair ? l("核对两份答卷", "Check both replies") : l("核对答卷", "Check reply")}</button>
      {outcome.status === "error" && <p role="alert">
        {page ? errorMessage(outcome.code, l, true) : l("答卷 ", "Reply ") + index + " · " + errorMessage(reason, l)}</p>}
    </form>
    {page && outcome.status === "ready" && <p className="dq-rebuilt" role="status">
      {l("页面与按内置样本重建的文件逐字节一致。下方可下载核对后的原始答卷。",
        "The entire page matches the reconstruction from the built-in sample. Original answers are available below.")}
    </p>}
    {outcome.status === "ready" && <Received input={input} l={l} replies={outcome.data} />}
  </section>;
}
