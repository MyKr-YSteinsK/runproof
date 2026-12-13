import { useState, type FormEvent } from "react";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { DecisionReview } from "./DecisionReview";
import { checkRefundAdvice, openRefundInput } from "./refundInboxModel";
import type { RefundInput } from "./refundInboxModel";
import { RefundLookup } from "./RefundLookup";
import type { Reviewed } from "./decisionAssessment";
import "./refundInbox.css";

export default function RefundInbox({ l }: { l: Label }) {
  const [value, setValue] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<RefundInput>();
  const ready = outcome.status === "ready" && outcome.data;
  return <section className="dq-inbox rf-inbox" aria-labelledby="rf-title">
    <header className="dq-inbox-title">
      <h2 id="rf-title">{l("连续退款", "Refund batches")}</h2>
      {ready && <button id="rf-reset" type="button" onClick={() => {
        reset(); setValue({ pin: "" });
        requestAnimationFrame(() => document.getElementById("rf-file")?.focus());
      }}>{l("清空并换批次", "Clear and switch batch")}</button>}
    </header>
    {ready ? <RefundBatch input={ready} l={l} /> : <form onSubmit={event => {
      event.preventDefault();
      if (value.file && value.pin.trim() && outcome.status !== "busy") void check(() => openRefundInput(value));
    }}>
      <p>{l("维护者用私有索引按原序号查事件。只有匿名题面也可核对一至三份答卷。请分别从可信渠道取得文件指纹。",
        "With the private index, look up original events by number. A shared handout alone supports one to three replies. Obtain each digest separately from a trusted source.")}</p>
      <details><summary>{l("怎样取得文件？", "How do I get these files?")}</summary>
        <p>{l("用 demo.verify_refunds 核对全批原件。--share-task 生成可交给答题方的题面。--private-index 生成维护者私有索引，不要交给答题方。",
          "Check the complete batch with demo.verify_refunds. Use --share-task for respondents. Keep --private-index output with the maintainer.")}</p>
      </details>
      <DecisionInput name="rf-file" title={l("匿名题面或私有索引", "Handout or private index")} l={l} value={value}
        change={next => { reset(); setValue(next); }} />
      <button className="dq-next" id="rf-open" type="submit" disabled={!value.file || !value.pin.trim() || outcome.status === "busy"}>
        {outcome.status === "busy" ? l("正在核对…", "Checking…") : l("核对批次", "Check batch")}</button>
      {outcome.status === "error" && <p role="alert">{errorMessage(outcome.code, l)}</p>}
    </form>}
  </section>;
}

function RefundBatch({ input, l }: { input: RefundInput; l: Label }) {
  const [turn, select] = useState(1);
  const locate = (n: number) => {
    select(n);
    requestAnimationFrame(() => document.getElementById("rf-record")?.focus());
  };
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }, { pin: "" }]);
  const { outcome, reset, check } = useFileCheck<Reviewed>();
  const [slot, code] = outcome.status === "error" ? outcome.code.split("/") : [];
  const busy = outcome.status === "busy";
  const enabled = !busy && files.every(f => f.file && f.pin.trim());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (enabled) void check(() => checkRefundAdvice(input, files));
  };
  const label = (i: number) => l("答卷 ", "Reply ") + (i + 1);
  return <>
    <details className="rf-source">
      <summary>{input.index ? l("私有索引 · 原序号", "Private index · original order") : l("匿名题面", "Public handout")} · {input.questions.length} {l("笔", "requests")} · {input.pin.slice(0, 12)}…</summary>
      <code>SHA-256 {input.pin}</code>
      {input.index && <>
        <code>{l("批次", "Run")} · {input.index.run_id}</code>
        <code>{l("清单", "Manifest")} SHA-256 · {input.index.manifest_sha256}</code>
        <code>{l("公开题面", "Public handout")} SHA-256 · {input.index.questions_sha256}</code>
      </>}
    </details>
    {input.index ? <RefundLookup turns={input.index.turns} turn={turn} locate={locate} l={l} /> :
    <p role="status">{l("题号按匿名编号排列，与原始退款顺序无关。这里只核对题面事实和文件指纹，无法证明身份或业务结果。",
      "Numbers follow anonymous IDs, not the original refund order. These checks cover supplied facts and file digests only. Identity and business outcomes are unverified.")}</p>}
    <form onSubmit={submit}>
      <h3>{l("核对收到的答卷", "Check received replies")}</h3>
      <div className="dq-filter" role="group" aria-label={l("答卷数量", "Reply count")}>
        {[1, 2, 3].map(n => <button type="button" key={n} id={"rf-count-" + n} aria-pressed={files.length === n} onClick={() => {
          if (n === files.length) return;
          reset(); setFiles(Array.from({ length: n }, (_, i) => files[i] ?? { pin: "" }));
        }}>{l(["单份核对", "两份对照", "三份横向对照"][n - 1], ["One reply", "Compare two", "Compare three"][n - 1])}</button>)}
      </div>
      <div className="dq-inputs">
        {files.map((entry, i) => <DecisionInput key={i} l={l} name={"rf-reply-" + (i + 1)}
          title={label(i)} value={entry} change={next => {
            reset(); setFiles(current => current.map((item, j) => i === j ? next : item));
          }} />)}
      </div>
      <button className="dq-next" id="rf-compare" type="submit" disabled={!enabled}>
        {busy ? l("正在核对…", "Checking…") : l("逐笔核对", "Check replies")}</button>
      {outcome.status === "error" && <p role="alert">{l("答卷 ", "Reply ")}{slot} · {errorMessage(code, l)}</p>}
    </form>
    {outcome.status === "ready" && <RefundResults review={outcome.data} input={input} locate={locate} l={l} labels={files.map((_, i) => label(i))} />}
  </>;
}

function RefundResults({ review, input, l, labels, locate }: {
  review: Reviewed; input: RefundInput; l: Label; labels: string[]; locate: (n: number) => void;
}) {
  const risks = review.rows.filter(row => row.suggestions.some(s => s.advice === "retry")).length;
  return <>
    <p className="rf-risk" role="status" data-danger={risks > 0}>
      {l(`有 ${risks} 笔被建议重发。核对结果不授权再次退款。`,
        `Retry suggested for ${risks} requests. No refund retry is authorized.`)}
    </p>
    <DecisionReview input={input} review={review} labels={labels} l={l} trace={null}
      detail={(row, i) => <>
        <code>{l("匿名编号", "Anonymous ID")} · {row.question.id}</code>
        {input.index && <button type="button" onClick={() => locate(i + 1)}>
          {l(`查原第 ${i + 1} 笔事件`, `Inspect original request ${i + 1}`)}
        </button>}
      </>} />
  </>;
}
