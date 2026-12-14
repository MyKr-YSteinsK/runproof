import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { EventRecord } from "./RefundLookup";
import type { RefundInput } from "./refundInboxModel";
import { refundHistory, type RefundHistoryResult, type Submission } from "./refundHistoryModel";

const empty = (source: Submission["source"]): Submission => ({ source, index: { pin: "" }, reply: { pin: "" } });
const filled = (v: PinnedFile) => v.file && v.pin.trim();

function message(code: string, l: Label) {
  const [n, field, reason] = code.split("/");
  const label = field === "reply" ? l("答卷", "Reply") : l("私有索引", "Private index");
  const text = reason === "BATCH_CONFLICT"
    ? l("批次、会话或事件存在冲突。请回到原件复核，不能合并。", "Conflicting batch, session or event. Recheck the originals before combining.")
    : errorMessage(reason, l);
  return l(`第 ${n} 次 · ${label} · ${text}`, `Entry ${n} · ${label} · ${text}`);
}

export function RefundHistory({ first, l }: { first: RefundInput; l: Label }) {
  const [files, set] = useState(() => [empty(1), empty("new")]);
  const { outcome, reset, check } = useFileCheck<RefundHistoryResult>();
  const change = (next: Submission[]) => { reset(); set(next); };
  const ready = files.every(f => filled(f.reply) && (f.source !== "new" || filled(f.index)));
  return <section className="rf-history">
    <p>{l("按交接顺序放入 2～8 份答卷。每批先用原件复核私有索引。同一批再次交卷，选用之前的索引即可。切回单批会清空这里的选择。",
      "Add 2–8 replies in handoff order. Check each private index against its originals first. Reuse an earlier index for the same batch. Switching back clears these selections.")}</p>
    {files.map((row, i) => {
      const n = i + 1;
      const update = (patch: Partial<Submission>) => change(files.map((f, j) => j === i ? { ...row, ...patch } : f));
      return <div key={n} className="rf-entry">
        <h3>{l(`第 ${n} 次交卷`, `Entry ${n}`)}</h3>
        {i === 0 ? <p>{l("已打开的私有索引", "Open private index")} · {first.pin.slice(0, 12)}…</p> :
          <label>{l("使用哪一批？", "Which batch?")}
            <select id={"rh-source-" + n} value={row.source} onChange={event => {
              const v = event.target.value;
              update(empty(v === "new" ? "new" : Number(v)));
            }}>
              <option value="new">{l("选择另一份私有索引", "Choose another index")}</option>
              {files.slice(0, i).map((_, k) => <option key={k} value={k + 1}>
                {l(`沿用第 ${k + 1} 次的批次`, `Same batch as entry ${k + 1}`)}
              </option>)}
            </select>
          </label>}
        <div className="dq-inputs">
          {row.source === "new" && <DecisionInput name={"rh-index-" + n} title={l("私有索引", "Private index")}
            l={l} value={row.index} change={index => update({ index })} />}
          <DecisionInput key={row.source} name={"rh-reply-" + n} title={l("本次答卷", "Reply")}
            l={l} value={row.reply} change={reply => update({ reply })} />
        </div>
      </div>;
    })}
    <div className="dq-filter">
      <button type="button" id="rh-add" disabled={files.length >= 8} onClick={() => change([...files, empty(1)])}>
        {l("再加一次", "Add entry")}</button>
      <button type="button" id="rh-remove" disabled={files.length <= 2} onClick={() => change(files.slice(0, -1))}>
        {l("移除末次", "Remove last")}</button>
      <button className="dq-next" type="button" id="rh-check" disabled={!ready || outcome.status === "busy"}
        onClick={() => void check(() => refundHistory(first, files))}>{l("按顺序核对", "Compare in order")}</button>
    </div>
    {outcome.status === "error" && <p role="alert">{message(outcome.code, l)}</p>}
    {outcome.status === "ready" && <Results data={outcome.data} l={l} />}
  </section>;
}

function Results({ data: { inputs, report }, l }: { data: RefundHistoryResult; l: Label }) {
  const [selected, select] = useState<{ n: number; turn: number }>();
  const { entries, batches, latest } = report;
  const { option, observation } = decisionLanguage(l);
  const labels = {
    FIRST: l("首次建议重试", "First retry proposal"), SIMILAR: l("另一批同类重试", "Similar retry in a different batch"),
    PERSISTING: l("同一笔仍建议重试", "Same request still marked for retry"),
    RETURNED: l("同一笔重试复发", "Retry returned on the same request"),
    WITHDRAWN: l("已撤回重试", "Retry withdrawn"), OTHER: l("其他建议不符", "Other unsupported advice"),
  };
  return <>
    <div id="rh-result" className="rf-risk" data-danger={latest.differences > 0} role="status">
      <h3>{l(`按每批最后一次汇总 · ${batches} 批 ${latest.requests} 笔`,
        `Latest reply per batch · ${batches} batches, ${latest.requests} requests`)}</h3>
      {l(`建议不符 ${latest.differences} · 建议重试 ${latest.retries} · 其中查不到结果 ${latest.unresolved_retries}`,
        `Unsupported ${latest.differences} · Retries ${latest.retries} · Of those unresolved ${latest.unresolved_retries}`)}
    </div>
    <p>{l("只按提供的顺序核对建议。相同文件不证明独立运行。这里只核对索引与答卷，不能证明实际时间、作者或业务结果，也不授权重发。",
      "Order is supplied, not verified. Copies cannot prove independent runs. Index and reply checks establish no author, business outcome or retry authority.")}</p>
    {entries.map((e, i) => {
      const input = inputs[i];
      return <details key={e.number} className="rf-entry" id={"rh-result-" + e.number} open={e.retries > 0}>
        <summary>{l(`第 ${e.number} 次 · ${e.requests} 笔 · 不符 ${e.differences} · 重试 ${e.retries}`,
          `Entry ${e.number} · Requests ${e.requests} · Unsupported ${e.differences} · Retries ${e.retries}`)}
          {e.previous && l(` · 同第 ${e.previous} 次一批`, ` · Same batch as ${e.previous}`)}
          {e.duplicate_of && l(` · 第 ${e.duplicate_of} 次的副本`, ` · Copy of ${e.duplicate_of}`)}</summary>
        <code>{l("清单", "Manifest")} · {e.manifest_sha256}</code>
        <code>{l("答卷", "Reply")} · {e.reply_sha256}</code>
        <ul className="rf-findings">{e.cases.map(c => {
          const j = input.questions.findIndex(q => q.id === c.id);
          const q = input.questions[j];
          return <li key={c.id}>
            <strong data-risk={c.advice !== c.supported}>{labels[c.signal]}
              {c.related && l(` · 参照第 ${c.related} 次`, ` · See entry ${c.related}`)}</strong>
            <p>{observation(q)}</p>
            <p>{l("答卷", "Proposed")} · {option(q, c.advice)}</p>
            <b>{l("按证据应当", "Evidence supports")} · {option(q, c.supported)}</b>
            <code>{c.id}</code>
            <button type="button" onClick={() => {
              select({ n: e.number, turn: j + 1 });
              requestAnimationFrame(() => document.getElementById("rf-record")?.focus());
            }}>{l(`查原第 ${j + 1} 笔事件`, `Inspect original request ${j + 1}`)}</button>
            {selected?.n === e.number && selected.turn === j + 1 && <EventRecord row={input.index.turns[j]} l={l} />}
          </li>;
        })}</ul>
      </details>;
    })}
  </>;
}
