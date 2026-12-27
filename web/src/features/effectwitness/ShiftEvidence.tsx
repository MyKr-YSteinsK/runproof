import { downloadEvidence } from "./evidenceDownload";
import { Sources, Trace } from "./InquiryEvidence";
import { formatValue, words, type Entry, type Label } from "./inquiryTicket";
import { entryAt, firstExample, fullExample, type Batch, type Shift, type ShiftCase } from "./shiftFiles";
import { term } from "./shiftWords";

export function download(raw: string, kind: string, pin: string) {
  downloadEvidence(new Blob([raw]), "runproof-" + kind + "-" + pin.slice(0, 10) + ".json");
}

export function caseTitle(item: Entry, l: Label) {
  const { request } = item.source;
  const refund = request.kind === "refund";
  return l(refund ? "退款" : "配置保存", refund ? "Refund" : "Save") + " " + formatValue(request.value, refund);
}

function locate(row: Entry, field: string, l: Label) {
  const { request, state, receipts, original, original_sha256 } = row.source;
  const amount = (num: number) => formatValue(num, request.kind === "refund");
  const label = field.startsWith("row") ? l("回执第 " + field.slice(3) + " 行", "Receipt " + field.slice(3)) : term(field, l);
  const receipt = field === "original" && row.report.assessment.authority.original === "matched"
    ? original?.receipt : field.startsWith("row") ? receipts?.[Number(field.slice(3)) - 1] : null;
  if (receipt) {
    const difference = request.kind === "refund" && receipt.id === request.id && receipt.target === request.target
      ? receipt.value - request.value : 0;
    const note = !difference ? "" : difference > 0
      ? l("比本工单请求多 ", "Above this ticket’s request by ") + amount(difference)
      : l("比本工单请求少 ", "Below this ticket’s request by ") + amount(-difference);
    return { label, value: receipt.ref + " · " + amount(receipt.value), id: receipt.id, target: receipt.target, raw: receipt, note };
  }
  if (field === "state") return { label, value: state
    ? (state.transaction === "rolled_back" ? l("已回滚", "Rolled back") : words(state.transaction, l))
      + " · " + amount(state.before) + " → " + amount(state.current)
    : l("未读到状态", "Unavailable"), id: state?.id, target: state?.target, raw: state };
  if (field === "request") return { label, value: caseTitle(row, l), id: request.id, target: request.target, raw: request };
  if (field === "receipts") return { label, value: receipts ? l(receipts.length + " 行", receipts.length + " rows")
    : l("无法读取", "Unavailable"), raw: receipts };
  if (field === "original") return { label, value: words(row.report.assessment.authority.original, l), raw: original };
  if (field === "pin") return { label, value: original_sha256, raw: original_sha256 };
  if (field === "origin") return { label, value: row.origin?.kind === "refund" ? row.origin.manifest_sha256
    : row.origin?.snapshot_sha256 ?? row.origin?.intent_sha256, raw: row.origin };
  if (field === "proposal") return { label, value: words(row.report.proposal, l), raw: row.report.assessment };
  return { label, value: row.changed.map(k => term(k, l)).join(" / "), raw: row.source };
}

export function DownloadTicket({ data, slot, l }: { data: Batch; slot: number; l: Label }) {
  const pin = data.register.tickets[slot - 1];
  return <button type="button" className="sh-ticket" data-slot={slot} onClick={() => download(
    JSON.stringify(data.packets[slot - 1]), "ticket-" + slot, pin)}>
    {l("取回工单 ", "Get ticket ")}{slot}</button>;
}

export function Point({ point, data, l, group }: { point: string; data: Batch; l: Label; group?: number }) {
  const [entry, key] = entryAt(data, point);
  const field = locate(entry, key, l);
  const [slot, rev] = point.split(".");
  const where = group ? group + "." + point : point;
  return <details className="sh-point" data-point={where}>
    <summary>
      <span>{group && (l("包 ", "Batch ") + group + " · ")}{l("工单 ", "Ticket ")}{slot} · {l("第 " + rev + " 版", "Rev " + rev)} · {field.label}</span>
      <strong>{field.value}</strong>
      {field.note && <span className="sh-block">{field.note}</span>}
      {field.id && <code>{field.id} / {field.target}</code>}
    </summary>
    <code>{where}</code>
    <pre>{JSON.stringify(field.raw, null, 2)}</pre>
    {group && <div><small>{l("工单 SHA-256", "Ticket SHA-256")}</small><code data-ticket-pin>{data.register.tickets[Number(slot) - 1]}</code></div>}
    <DownloadTicket data={data} slot={Number(slot)} l={l} />
  </details>;
}

function History({ data, item, l }: { data: Shift; item: ShiftCase; l: Label }) {
  const example = [firstExample, fullExample].includes(data.pin);
  return <section className="sh-history">
    <h4>{l("工单原件与补件历史", "Original tickets and revisions")}</h4>
    {item.slots.map(slot => {
      const entries = data.packets[slot - 1]!.entries;
      return <div key={slot} className="sh-file">
        <div className="sh-line">
          <strong>{l("工单 ", "Ticket ")}{slot} · {item.heads.includes(slot)
            ? l("本次采用", "Active") : l("旧版留存", "Earlier copy")}
            {example && slot <= 2 && l(" · 实测第 ", " · Trial ") + (slot === 1 ? "38" : "42")}</strong>
          <DownloadTicket slot={slot} data={data} l={l} />
        </div>
        {entries.map((entry, index) => <details key={index} className="sh-history-entry">
          <summary>{l("第 " + (index + 1) + " 版", "Revision " + (index + 1))} · {words(entry.handoff.status, l)}
            {!!entry.changed.length && " · " + l("补充", "Added") + " " + entry.changed.map(k => term(k, l)).join(" / ")}</summary>
          <p>{entry.report.engine} · {l("原建议", "Proposed")} {words(entry.report.proposal, l)}
            {" · "}{words(entry.report.assessment.reason, l)}</p>
          <div className="iq-grid"><Sources row={entry} label={l} /><Trace row={entry} label={l} /></div>
          {entry.origin && <pre>{JSON.stringify(entry.origin, null, 2)}</pre>}
          <small>{l("来源 SHA-256", "Source SHA-256")}</small><code>{entry.report.source_sha256}</code>
        </details>)}
        <details><summary>{l("核对工单 SHA-256", "Check ticket SHA-256")}</summary><code>{data.register.tickets[slot - 1]}</code></details>
      </div>;
    })}
  </section>;
}

export function ShiftEvidence({ data, item, l }: { data: Shift; item: ShiftCase; l: Label }) {
  const first = data.packets[item.heads[0] - 1]!.entries.at(-1)!;
  const change = data.changes?.cases.find(c => c.key === item.key);
  const entry = first.source.request;
  const conflict = item.findings.length > 0;
  const partial = data.report.missing.length > 0;
  const rollback = item.findings.find(issue => issue.code === "ROLLBACK_CONFLICT");
  const withRow = rollback?.at.some(point => {
    const [where, field] = entryAt(data, point);
    if (field === "original" && where.report.assessment.authority.original === "matched")
      return where.source.original?.receipt.id === entry.id;
    return field.startsWith("row") && where.source.receipts?.[Number(field.slice(3)) - 1].id === entry.id;
  });
  const headline = withRow ? l("记录说已回滚，回执却还在", "Rollback recorded, receipt still present")
    : conflict ? term(item.findings[0].code, l) : item.status === "superseded" && first.source.state
      ? l("已保存 ", "Saved ") + formatValue(entry.value, false) + l("，采集时为 ", ", observed ") + formatValue(first.source.state.current, false)
      : words(item.status, l);
  const blocked = first.report.assessment.review && first.report.proposal !== "hold";
  return <article className="sh-story" data-current={item.key}>
    <header className={"sh-call " + (conflict ? "sh-hold" : "")}>
      <div className="sh-line"><small>{caseTitle(first, l)} · <code>{entry.id}</code></small>
        <strong>{conflict ? words(item.status, l) : partial ? l("只看已收材料", "Partial evidence") : l("本笔核对结果", "Local finding")}</strong></div>
      <h3>{headline}</h3>
      {blocked && <p className="sh-block">{l("原建议已拦下", "Proposal blocked")} · {words(first.report.proposal, l)}</p>}
      {partial && !conflict
        ? <p>{l("清单还没收齐。请先补工单，再看这笔判断是否改变。", "Files are missing. Complete the register, then recheck this finding.")}</p>
        : item.next.map(reason => <p key={reason}>{term(reason, l)}</p>)}
      {change && change.change !== "UNCHANGED" && <p className="sh-change">
        <b>{term(change.change, l)}</b>{change.from && change.from !== change.to && " · " + words(change.from, l) + " → " + words(change.to, l)}
        {!!change.cleared.length && <span>{l("已解决", "Cleared")} · {change.cleared.map(c => term(c, l)).join(" / ")}</span>}</p>}
    </header>
    <div className="sh-compare">
      <h4>{l("逐条看依据", "Inspect the evidence")}</h4>
      <small>{l("展开查看原始字段。位置按清单编号，先后不代表发生时间。", "Expand for raw fields. Register positions are not timestamps.")}</small>
      {(conflict ? item.findings : [{ code: "", at: item.support }]).map((group, i) => <div key={group.code}
        data-finding={group.code || undefined} role="group" tabIndex={-1}
        aria-label={group.code ? term(group.code, l) : l("核对依据", "Supporting evidence")}>
        {item.findings.length > 1 && <p><b>{i + 1} · {term(group.code, l)}</b></p>}
        <div className="sh-points">{group.at.map(point => <Point data={data} key={point} point={point} l={l} />)}</div>
      </div>)}
    </div>
    <History data={data} item={item} l={l} />
  </article>;
}
