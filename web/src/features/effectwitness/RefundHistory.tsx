import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { EventRecord } from "./RefundLookup";
import type { RefundInput } from "./refundInboxModel";
import { matchHistory, refundHistory, type RefundHistoryResult, type Submission } from "./refundHistoryModel";
import { downloadEvidence } from "./evidenceDownload";
import { RefundRisk } from "./RefundRisk";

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

export function RefundRecord({ record, l, shared = false, paired = false, kind = "history" }: {
  record: RefundHistoryResult["record"]; l: Label; kind?: "history" | "trend" | "peers" | "retest"; paired?: boolean; shared?: boolean;
}) {
  const id = { history: "rh", trend: "rr", peers: "rp", retest: "rtr" }[kind];
  const retest = kind === "retest";
  const risk = kind === "trend" || kind === "peers";
  const fileName = risk ? "risk" : kind;
  const scope = shared ? " --shared" : "";
  const reply = paired ? " --pair FILE SHA256" : " --focus TASK_SHA256 FILE SHA256 [--full FILE SHA256]";
  const [saved, set] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<string>();
  return <div className={kind === "history" ? "rf-baseline" : "rr-file"}>
    <button type="button" id={id + "-save"} onClick={() =>
      downloadEvidence(record.file, "refund-" + fileName + "-" + record.pin.slice(0, 12) + ".json")}>
      {retest ? l("下载复测核对单", "Download retest record") :
        risk ? l("下载风险明细", "Download risk breakdown") : l("下载跨批核对单", "Download batch history")}</button>
    <code id={id + "-pin"}>{record.pin}</code>
    <details>
      <summary>{retest ? l("复核收到的复测核对单", "Verify a saved retest record") :
        risk ? l("复核收到的风险明细", "Verify saved risk breakdown") : l("复核收到的跨批核对单", "Verify a saved batch history")}</summary>
      <p>{paired ? l("请按原顺序载入原答卷，使用同一份运行记录。核对单含错题编号，只交给复核人。",
        "Keep the original reply order and use the same run file. Share error IDs only with reviewers.") :
        retest ? l("请使用相同的原答卷顺序、专项答卷和整批答卷。只有专项时，两边都留空整批答卷。核对单含错题编号，只交给复核人。",
        "Use the same source order and focused reply. Include the full reply only if the sender did. Keep error IDs with reviewers.") :
        l("分别保存指纹和各次原件。按原顺序核对后，选择对方的核对单。以下命令可从原始事件和业务库独立复算。",
          "Keep digests separate. Load the same originals in order and select the received record. Recompute independently from events and databases with the following command.")}</p>
      <code>{retest ? "demo.refund_retest" + scope + reply + " --check-record FILE SHA256" :
        "demo.refund_history " + (kind === "peers" ? "--peers " : "") + (risk ? "--check-risk" : "--check-history")}</code>
      <DecisionInput name={id + "-proof"} title={l("收到的核对单", "Received record")} l={l} value={saved}
        change={value => { reset(); set(value); }} />
      <button type="button" id={id + "-verify"} disabled={!filled(saved) || outcome.status === "busy"}
        onClick={() => void check(() => matchHistory(record, saved))}>{l("复算核对单", "Recompute record")}</button>
      {outcome.status === "ready" && <p id={id + "-match"} role="status">{l("收到的核对单与本次逐项复算一致。", "The saved record matches the recomputation.")}</p>}
      {outcome.status === "error" && <p id={id + "-error"} role="alert">{outcome.code === "HISTORY_MISMATCH"
        ? l("核对单与本次结果不符。请检查原件与交卷顺序。", "Record mismatch. Check original files and entry order.")
        : errorMessage(outcome.code, l)}</p>}
    </details>
  </div>;
}

function Results({ data: { inputs, report, record, pending, risk, riskFile }, l }: { data: RefundHistoryResult; l: Label }) {
  const [selected, select] = useState<{ n: number; turn: number }>();
  const { entries, batches, latest } = report;
  const [target, choose] = useState(0);
  const inspect = (n: number, turn: number) => {
    const panel = document.getElementById("rh-result-" + n);
    if (panel instanceof HTMLDetailsElement) panel.open = true;
    select({ n, turn });
    requestAnimationFrame(() => document.getElementById("rf-record")?.focus());
  };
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
    {pending.length > 0 && <div className="rh-pending">
      <label>{l("最近仍有分歧的建议 · 优先看结果不明时的重试", "Latest unsupported advice · Unresolved retries first")}
        <select id="rh-pending" value={target} onChange={event => choose(Number(event.target.value))}>
          {pending.map(({ n, turn, finding }, i) => <option key={finding.id} value={i}>
            {l(`第 ${n} 次 · 原第 ${turn} 笔`, `Entry ${n} · Request ${turn}`)} · {labels[finding.signal]}
          </option>)}
        </select>
      </label>
      <button type="button" id="rh-jump" onClick={() => inspect(pending[target].n, pending[target].turn)}>
        {l("查看这笔建议和原事件", "Inspect advice and original event")}</button>
    </div>}
    <RefundRisk report={risk} l={l} inspect={(number, group) => {
      const row = entries[number - 1].cases.find(c => c.supported === group && c.advice !== group);
      if (row) inspect(number, inputs[number - 1].questions.findIndex(q => q.id === row.id) + 1);
    }}>
      <RefundRecord record={riskFile} l={l} kind="trend" />
    </RefundRisk>
    <RefundRecord record={record} l={l} />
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
            <button type="button" onClick={() => inspect(e.number, j + 1)}>
              {l(`查原第 ${j + 1} 笔事件`, `Inspect original request ${j + 1}`)}
            </button>
            {selected?.n === e.number && selected.turn === j + 1 && <EventRecord row={input.index.turns[j]} l={l} />}
          </li>;
        })}</ul>
      </details>;
    })}
  </>;
}
