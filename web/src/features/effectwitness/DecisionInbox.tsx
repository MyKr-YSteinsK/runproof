import { lazy, Suspense, useState, type FormEvent } from "react";
import type { Label } from "./DecisionExercise";
import { openDecisionPage, type ReviewKind } from "./decisionVerdict";
import { openReplies, RepairableReply, practicePin, type Handout, type Reply } from "./decisionFiles";
import { ReplyRepair } from "./ReplyRepair";
import { comparePeers, reviewDecisions } from "./decisionAssessment";
import { DecisionReview } from "./DecisionReview";
import { useTrace } from "./DecisionTrace";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";

const ReceivedVersions = lazy(() => import("./ReceivedVersions"));

type Props = { input: Handout; l: Label };

function Received({ input, l, replies }: Props & { replies: Reply[] }) {
  const trace = useTrace(input);
  const review = replies.length === 3 ? comparePeers(input, replies) : reviewDecisions(input, replies);
  return <DecisionReview input={input} review={review}
    labels={replies.map((_, i) => l("收到的答卷 ", "Received reply ") + (i + 1))} l={l} trace={trace} />;
}

export function DecisionInbox({ input, l, versions, initialPage }: Props & { versions: () => void; initialPage: boolean }) {
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }]);
  const { reset, check, outcome } = useFileCheck<{ replies: Reply[]; kind: ReviewKind; pin?: string }>();
  const [page, setPage] = useState(initialPage);
  const pair = files.length === 2;
  const triple = files.length === 3;
  const switchInput = (count: 1 | 2 | 3 | "page") => {
    if ((page ? "page" : files.length) === count) return;
    reset();
    const previous = page || count === "page" ? [] : files;
    setFiles(Array.from({ length: count === "page" ? 1 : count }, (_, i) => previous[i] ?? { pin: "" }));
    setPage(count === "page");
  };
  const ready = files.every(f => f.file && f.pin.trim());
  const busy = outcome.status === "busy";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || busy) return;
    void check(async () => {
      if (page) return openDecisionPage(input, files[0].file!, files[0].pin);
      return { kind: "ordinary", replies: await openReplies(input, files) };
    });
  };
  const [index, reason] = outcome.status === "error" ? outcome.code.split("/") : [];
  const draft = !page && outcome.status === "error" && outcome.cause instanceof RepairableReply ? outcome.cause : null;
  return <section className="dq-inbox">
    <header className="dq-inbox-title"><h2>{l("核对收到的答卷", "Check received answers")}</h2>
      <button type="button" id="dq-ordered" onClick={versions}>{l("按改版顺序另选文件", "Choose files in version order")}</button>
    </header>
    <p>{l("请从答题者单独取得每份答卷的指纹。文件在本页读取，不上传。核对无法证明是谁作答。",
      "Obtain each answer fingerprint separately. Files stay on this device. These checks cannot identify the respondent.")}</p>
    <details><summary>{l("当前题面", "Current handout")} · {input.pin.slice(0, 12)}…</summary>
      <code>SHA-256 {input.pin}</code></details>
    <form onSubmit={submit}>
      <div className="dq-filter" role="group" aria-label={l("答卷数量", "Reply count")}>
        <button type="button" aria-pressed={!page && files.length === 1} onClick={() => switchInput(1)}>{l("单份核对", "One reply")}</button>
        <button type="button" aria-pressed={pair} onClick={() => switchInput(2)}>{l("两份对照", "Compare two")}</button>
        <button type="button" id="dq-three" aria-pressed={triple} onClick={() => switchInput(3)}>{l("三份横向对照", "Compare three")}</button>
        {input.pin === practicePin && <button type="button" aria-pressed={page} onClick={() => switchInput("page")}>
          {l("核对复核页或改版报告", "Check review or version report")}</button>}
      </div>
      {page && <p>{l("可核对一至三份答卷的复核页，或两版、三版改版报告。请单独取得整页指纹，先不要打开 HTML。这里只读文件字节，用内置样本重新生成并比较整页。独立复算仍需两组原件。",
        "For one to three replies or an ordered version report, obtain the page digest separately. Leave the HTML closed. Compare its bytes with a reconstruction from the built-in sample. Independent verification still requires both original sources.")}</p>}
      {triple && <p>{l("三份答卷并列核对，编号只代表下方位置。每份都按当时的证据判断，两份或三份选同一项也可能出错。",
        "The numbers identify file slots only. Each reply is checked against the original evidence. Even unanimous advice can be wrong.")}</p>}
      <div className="dq-inputs">
        {files.map((entry, i) => <DecisionInput key={page ? "document" : i} l={l} page={page}
          name={page ? "dq-document" : "dq-reply-" + (i + 1)}
          value={entry} title={page ? l("复核页或改版报告", "Review or version report") : l("答卷 ", "Reply ") + (i + 1)} change={next => {
            reset();
            setFiles(current => current.map((value, j) => i === j ? next : value));
          }} />)}
      </div>
      <button type="submit" className="dq-next" disabled={!ready || busy} id="dq-receive">
        {busy ? l("正在核对…", "Checking…") : page ? l("在本机重建并比对", "Rebuild and compare locally")
          : triple ? l("核对三份答卷", "Check all three replies")
          : pair ? l("核对两份答卷", "Check both replies") : l("核对答卷", "Check reply")}</button>
      {outcome.status === "error" && !draft && <p role="alert">
        {page ? errorMessage(outcome.code, l, true) : l("答卷 ", "Reply ") + index + " · " + errorMessage(reason, l)}</p>}
    </form>
    {draft && <ReplyRepair input={input} draft={draft} position={index} l={l} />}
    {page && outcome.status === "ready" && <p className="dq-rebuilt" role="status">
      {l("收到的整页与内置样本重建结果逐字节一致。独立核验仍需两组原件。",
        "The entire file matches the built-in reconstruction. Independent verification still needs both original sources.")}
      <code>{l("收到的文件", "Received file")} SHA-256 {outcome.data.pin}</code>
    </p>}
    {outcome.status === "ready" && (outcome.data.kind === "versions" ?
      <Suspense fallback={<p role="status">{l("正在加载…", "Loading…")}</p>}>
        <ReceivedVersions input={input} l={l} replies={outcome.data.replies} />
      </Suspense> : <Received input={input} l={l} replies={outcome.data.replies} />)}
  </section>;
}
