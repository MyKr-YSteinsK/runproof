import { useState } from "react";
import { AdviceForm } from "./AdviceForm";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { DecisionReview } from "./DecisionReview";
import { roleTitle, VersionReview } from "./VersionReview";
import { roles } from "./decisionVersions";
import { checkRefundAdvice, openRefundInput } from "./refundInboxModel";
import type { RefundInput } from "./refundInboxModel";
import { RefundLookup } from "./RefundLookup";
import { RefundFollowup } from "./RefundFollowup";
import { RefundReceipt } from "./RefundReceipt";
import { refundFollowup } from "./refundFollowupModel";
import { RefundHistory, RefundRecord } from "./RefundHistory";
import { RefundAnswer } from "./RefundAnswer";
import { DecisionShare } from "./DecisionShare";
import { RefundRisk } from "./RefundRisk";
import { RefundRetest } from "./RefundRetest";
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
      <p>{l("用匿名题面直接作答或核对收到的答卷。维护者可用私有索引按原序号查事件。请分别从可信渠道取得文件指纹。",
        "Use a public handout to answer or check replies. Maintainers can use a private index to trace events. Obtain each digest separately from a trusted source.")}</p>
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
  const [answering, setAnswering] = useState(false);
  const [scope, setScope] = useState<"single" | "history" | "receipt">("single");
  const locate = (n: number) => {
    select(n);
    requestAnimationFrame(() => document.getElementById("rf-record")?.focus());
  };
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
    {input.index && <div className="dq-filter" role="group" aria-label={l("核对范围", "Scope")}>
      <button type="button" id="rf-single" aria-pressed={scope === "single"} onClick={() => setScope("single")}>
        {l("只查本批", "Single batch")}</button>
      <button type="button" id="rf-handoff" aria-pressed={scope === "receipt"} onClick={() => setScope("receipt")}>
        {l("接收私有清单", "Receive private list")}</button>
      <button type="button" id="rf-history" aria-pressed={scope === "history"} onClick={() => setScope("history")}>
        {l("跨批查重试", "Track retries across batches")}</button>
    </div>}
    {scope === "receipt" && input.index && <RefundReceipt input={input} l={l}>
      {(review, versions) => <>
        <CheckedRefund input={input} l={l} review={review} locate={locate} versions={versions} received />
        <RefundLookup turns={input.index!.turns} turn={turn} locate={locate} l={l} />
      </>}
    </RefundReceipt>}
    {scope === "history" ? <RefundHistory first={input} l={l} /> : input.index
      ? scope === "single" && <RefundLookup turns={input.index.turns} turn={turn} locate={locate} l={l} /> :
    <p role="status">{l("题号按匿名编号排列，与原始退款顺序无关。这里只核对题面事实和文件指纹，无法证明身份或业务结果。",
      "Numbers follow anonymous IDs, not the original refund order. These checks cover supplied facts and file digests only. Identity and business outcomes are unverified.")}</p>}
    {!input.index && <>
      <div className="dq-filter" role="group" aria-label={l("题面用途", "Use handout")}>
        <button type="button" id="rf-answer" aria-pressed={answering} onClick={() => setAnswering(true)}>{l("自己作答", "Answer questions")}</button>
        <button type="button" id="rf-receive" aria-pressed={!answering} onClick={() => setAnswering(false)}>{l("核对答卷", "Check replies")}</button>
      </div>
      <div hidden={!answering}><RefundAnswer input={input} l={l} /></div>
    </>}
    {scope === "single" && !answering && <AdviceForm l={l} read={async (files, versions) => {
      const review = await checkRefundAdvice(input, files);
      return { ...review, followup: await refundFollowup(input, review, versions) };
    }} allowSingle
      versionLabels={roles.map(role => roleTitle(role, l))}>
      {(review, _, versions) => <CheckedRefund input={input} l={l} review={review} locate={locate} versions={versions} />}
    </AdviceForm>}
    {!input.index && <DecisionShare input={input} l={l} refunds />}
  </>;
}

function CheckedRefund({ review, input, l, versions, locate, received = false }: {
  review: Awaited<ReturnType<typeof checkRefundAdvice>> & { followup: Awaited<ReturnType<typeof refundFollowup>> };
  input: RefundInput; l: Label; versions: boolean; locate: (n: number) => void; received?: boolean;
}) {
  return <>
    {review.followup && <RefundFollowup list={review.followup} locate={locate} l={l} received={received} />}
    {versions
      ? <VersionReview input={input} l={l} replies={review.results.map(r => r.reply)} showRetest
          refundOrder={input.index ? "original" : "anonymous"} locate={input.index ? locate : undefined} />
      : <RefundResults review={review} input={input} locate={locate} l={l}
          labels={review.results.map((_, i) => l("答卷 ", "Reply ") + (i + 1))} />}
  </>;
}

function RefundResults({ review, input, l, labels, locate }: {
  review: Awaited<ReturnType<typeof checkRefundAdvice>>;
  input: RefundInput; l: Label;
  labels: string[]; locate: (n: number) => void;
}) {
  const risks = review.rows.filter(row => row.suggestions.some(s => s.advice === "retry")).length;
  return <>
    <p className="rf-risk" role="status" data-danger={risks > 0}>
      {l(`有 ${risks} 笔被建议重发。核对结果不授权再次退款。`,
        `Retry suggested for ${risks} requests. No refund retry is authorized.`)}
    </p>
    <DecisionReview input={input} review={review} labels={labels} l={l} trace={null}
      overview={reveal => review.peers && <RefundRisk report={review.peers.report} l={l} inspect={(n, group) => {
        const mismatch = review.rows.find(r => r.supported === group && r.suggestions[n - 1].advice !== group);
        if (mismatch) reveal(mismatch.question.id);
      }}>
        <RefundRecord record={review.peers.record} l={l} kind="peers" />
        <RefundRetest input={input} review={review} l={l} reveal={reveal} />
      </RefundRisk>}
      detail={(row, i) => <>
        <code>{l("匿名编号", "Anonymous ID")} · {row.question.id}</code>
        {input.index && <button type="button" onClick={() => locate(i + 1)}>
          {l(`查原第 ${i + 1} 笔事件`, `Inspect original request ${i + 1}`)}
        </button>}
      </>} />
  </>;
}
