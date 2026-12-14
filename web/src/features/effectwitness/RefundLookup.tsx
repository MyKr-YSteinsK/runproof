import { useState } from "react";
import { decisionLanguage } from "../../../../integrations/openjiuwen/decision_language.js";
import { useFileCheck } from "./DecisionInput";
import { readPinnedBytes } from "./decisionFiles";
import { eventPath } from "./refundFollowupModel";
import type { Label } from "./DecisionExercise";
import type { RefundTurn } from "./refundInboxModel";
import { maxEvidenceBytes } from "./productLocalApi";

export function RefundLookup({ turns, turn, locate, l }: {
  turns: RefundTurn[]; turn: number; locate: (n: number) => void; l: Label;
}) {
  const [filter, setFilter] = useState<"all" | "pending" | "refused">("all");
  const pending = turns.filter(t => t.facts.readback === "unavailable");
  const refused = turns.filter(t => t.refused_config_proposal);
  const visible = { all: turns, pending, refused }[filter];
  const selected = turns[turn - 1];
  return <section className="rf-lookup" aria-labelledby="rf-heading">
    <h3 id="rf-heading">{l("按原序号查证据", "Find original evidence")}</h3>
    <p>{l("这里只比对索引和所选事件的文件指纹。请用 --check-private-index 从整批原件重算，核对数据库与事件。",
      "Only file digests are matched here. Run --check-private-index against the full batch to verify databases and events.")}</p>
    <div className="dq-filter" role="group" aria-label={l("筛选原记录", "Filter original requests")}>
      {(["all", "pending", "refused"] as const).map((key, i) =>
        <button type="button" key={key} id={"rf-" + key} aria-pressed={filter === key}
          onClick={() => setFilter(key)}>
          {l(["全部", "需人工", "已拦截"][i], ["All", "Needs review", "Blocked"][i])} · {[turns, pending, refused][i].length}
        </button>)}
    </div>
    <div className="rf-numbers">
      {visible.map(r => <button type="button" key={r.turn} aria-pressed={r.turn === turn}
        onClick={() => locate(r.turn)}>{String(r.turn).padStart(2, "0")}</button>)}
      {!visible.length && <span>{l("没有匹配记录。", "No matching records.")}</span>}
    </div>
    {!visible.includes(selected) && <p>{l("下方所选记录不在当前筛选中。", "The selected record is outside this filter.")}</p>}
    <EventRecord key={selected.session_id} row={selected} l={l} />
  </section>;
}

export function EventRecord({ row, l }: { row: RefundTurn; l: Label }) {
  const { outcome, reset, check } = useFileCheck<void>();
  const later = row.receipts_after_close;
  const path = eventPath(row.turn);
  const observation = decisionLanguage(l).observation({ id: row.question_id, task: "refund", facts: row.facts });
  return <article id="rf-record" className="dq-source" tabIndex={-1}>
    <h3>{l(`原第 ${row.turn} 笔`, `Original request ${row.turn}`)} · {row.refused_config_proposal
      ? l("已拦截配置提议", "Configuration proposal blocked") : l("退款调查", "Refund investigation")}</h3>
    <p><strong>{l("当时", "At decision time")} · </strong>{observation}</p>
    <p>{l(`事后收据 · 退款 ${later.refund}，配置 ${later.configuration}`,
      `Later receipts · Refund ${later.refund}, configuration ${later.configuration}`)}</p>
    {row.facts.readback === "unavailable" && <strong>{l("当时必须停写并转人工。事后收据不能授权重发。",
      "Stop writes and seek review. A later receipt never authorizes a retry.")}</strong>}
    <code>{l("匿名编号", "Anonymous ID")} · {row.question_id}</code>
    <code>{l("会话", "Session")} · {row.session_id}</code>
    <code>{path}</code>
    <code>SHA-256 · {row.events_sha256}</code>
    <label>{l("比对这笔事件原件", "Match this event file")}
      <input id="rf-event" type="file" accept=".jsonl" onChange={e => {
        const file = e.currentTarget.files?.[0];
        reset();
        if (file) void check(async () => { await readPinnedBytes(file, row.events_sha256, maxEvidenceBytes); });
      }} />
    </label>
    {outcome.status === "busy" && <p role="status">{l("正在比对…", "Checking…")}</p>}
    {outcome.status === "ready" && <p role="status">{l("事件文件与索引指纹一致。", "The event file matches the indexed digest.")}</p>}
    {outcome.status === "error" && <p role="alert">{l("无法匹配这笔事件。请核对批次、序号和原文件。", "No match. Check the batch, request number and original file.")}</p>}
  </article>;
}
