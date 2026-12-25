import { useEffect, useRef, useState } from "react";
import { words, type Label } from "./inquiryTicket";
import { caseTitle, ShiftEvidence } from "./ShiftEvidence";
import { ShiftDownloads, ShiftTransfer } from "./ShiftTransfer";
import { ShiftCoverage } from "./ShiftCoverage";
import type { Crosscheck } from "./coverageModel";
import { ShiftSupplement } from "./ShiftSupplement";
import { ShiftReview } from "./ShiftReview";
import { ShiftWorksheet } from "./ShiftWorksheet";
import { checkedShift, firstExample, fullExample, pinned, request, reviewExample, type Shift, type ShiftCase, type ShiftInput } from "./shiftFiles";
import { shiftError, term } from "./shiftWords";

const nameOf = (row: ShiftCase) => "Q" + row.slots[0];

function Queue({ data, l }: { data: Shift; l: Label }) {
  const { report, packets, changes } = data;
  const [name, setName] = useState(() => changes?.cases.find(row => row.change === "NEW_HOLD")?.key ?? report.cases[0]?.key);
  const [filter, setFilter] = useState("all");
  const [query, search] = useState("");
  const area = useRef<HTMLDivElement>(null);
  const current = (row: ShiftCase) => packets[row.heads[0] - 1]!.entries.at(-1)!;
  const delta = (row: ShiftCase) => changes?.cases.find(c => c.key === row.key);
  const rows = report.cases.filter(row => {
    if (filter === "pending" && row.status !== "manual_review") return false;
    if (filter === "changed") {
      const change = delta(row);
      if (!change || change.change === "UNCHANGED" || (change.change === "STILL_HELD"
        && !change.new.length && !change.cleared.length && !row.slots.some(slot => changes?.added.includes(slot)))) return false;
    }
    const values = [nameOf(row), row.key, caseTitle(current(row), l), ...row.slots.flatMap(slot =>
      packets[slot - 1]!.entries.flatMap(({ source }) => [source.request.target,
        ...(source.receipts ?? []).map(receipt => receipt.ref), source.original?.receipt.ref ?? ""]))];
    return values.join(" ").toLowerCase().includes(query.trim().toLowerCase());
  });
  const item = rows.find(row => row.key === name) ?? rows[0];
  function choose(row: ShiftCase, fromReview = false, finding?: string) {
    if (fromReview) { search(""); setFilter("all"); }
    setName(row.key);
    if (fromReview || window.matchMedia("(max-width: 780px)").matches || (area.current?.getBoundingClientRect().top ?? 0) < 0) {
      requestAnimationFrame(() => {
        const panel = area.current;
        if (!panel || panel.querySelector<HTMLElement>(".sh-story")?.dataset.current !== row.key) return;
        const group = finding && Array.from(panel.querySelectorAll<HTMLElement>("[data-finding]"))
          .find(el => el.dataset.finding === finding);
        const target = group || panel;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: "start" });
      });
    }
  }
  return <>
    <div className="sh-layout">
      <div className="sh-left">
        <label>{l("查找请求、对象或回执号", "Find a request, target or receipt")}
          <input type="search" value={query} onChange={e => search(e.target.value)} /></label>
        <div className="sh-filters" role="group" aria-label={l("筛选", "Filter")}>
          {["all", "pending", ...(changes ? ["changed"] : [])].map(key => <button key={key} type="button"
            aria-pressed={filter === key} onClick={() => setFilter(key)}>
            {key === "all" ? l("全部", "All") : key === "pending" ? l("待查", "Held") : l("有变化", "Changed")}</button>)}
        </div>
        <nav aria-label={l("逐笔核对", "Review per request")} className="sh-queue">
          {rows.map(row => {
            const entry = current(row);
            const diff = delta(row);
            const flag = row.findings[0];
            return <button key={row.key} type="button" data-case={nameOf(row)} aria-pressed={row.key === item?.key}
              onClick={() => choose(row)}>
              <span>{nameOf(row)} · {caseTitle(entry, l)}</span>
              <code>{entry.source.request.id}</code>
              <small className={flag ? "sh-risk" : ""}>{diff && diff.change !== "UNCHANGED" && diff.change !== "STILL_HELD"
                ? term(diff.change, l) : flag ? term(flag.code, l) : words(row.status, l)}</small>
            </button>;
          })}
        </nav>
      </div>
      <div className="sh-right" ref={area} tabIndex={-1} aria-label={l("所选请求", "Selected request")} role="region">
        {item ? <ShiftEvidence key={item.key} data={data} item={item} l={l} /> :
          <p role="status">{l("无匹配请求。请清空搜索或切回全部。", "No matches. Clear the search or select All.")}</p>}
        <button type="button" className="sh-back" onClick={() => {
          const target = document.querySelector<HTMLButtonElement>(".sh-queue button[aria-pressed=true]");
          target?.focus(); target?.scrollIntoView({ block: "center" });
        }}>{l("回到列表", "Back to requests")} ↑</button>
      </div>
    </div>
    <ShiftReview data={data} l={l} inspect={(name, finding) => {
      const target = report.cases.find(c => nameOf(c) === name);
      if (target) choose(target, true, finding);
    }} />
  </>;
}

function Overview({ data, l, busy, finish, supply }: { data: Shift; l: Label; busy: boolean; finish: () => void; supply: () => void }) {
  const { report, changes, register } = data;
  const missing = report.missing;
  const highlight = (key: string) => changes?.cases.filter(r => r.change === key).length ?? 0;
  return <section className="sh-overview" aria-label={l("交接进度", "Handoff status")}>
    <div className="sh-line">
      <h3>{missing.length ? l("材料未收齐", "Incomplete transfer") : report.pending
        ? l("已收齐，仍有疑点", "All received, review needed") : l("清单内已核对", "Register checked")}</h3>
      <span className="sh-totals">
        <span>{l("工单", "Files")} <b>{register.tickets.length - missing.length}/{register.tickets.length}</b></span>
        <span>{l("请求", "Requests")} <b>{report.cases.length}</b></span>
        <span>{l("待查", "Held")} <b>{report.pending}</b></span>
      </span>
    </div>
    {!!missing.length && <div className="sh-gap">
      <div><p>{l("还缺工单 ", "Missing tickets ")}{missing.join(", ")} · {l("目前只看已收材料，请勿重发。", "Partial findings only. Do not retry.")}</p>
        <details><summary>{l("查看缺件的完整指纹", "Show missing file digests")}</summary>
          {missing.map(slot => <p key={slot}>{slot} · <code>{register.tickets[slot - 1]}</code></p>)}</details></div>
      {data.pin === firstExample
        ? <button className="sh-primary" type="button" disabled={busy} onClick={finish} data-action="finish">
          {l("补齐样例 7、8", "Add sample files 7 and 8")} →</button>
        : <button type="button" className="sh-primary" disabled={busy} onClick={supply}>{l("补齐缺件", "Supply tickets")}</button>}
    </div>}
    {changes && <p className="sh-delta" role="status">
      {changes.extended && <strong>{l("清单范围已扩展，请另存新指纹。", "Register expanded. Save the new digest.")}</strong>}
      {!!highlight("ADDED") && <span>{l("首次收到的请求", "New requests")} {highlight("ADDED")} · </span>}
      {l("新增工单 ", "Added files ")}{changes.added.join(", ")} · {l("转为待查", "New holds")} {highlight("NEW_HOLD")}
      {" · "}{l("继续待查", "Still held")} {highlight("STILL_HELD")} · {l("已查明", "Resolved locally")} {highlight("RESOLVED_LOCALLY")}
    </p>}
    {data.copies > 0 && <p>{l("忽略相同副本", "Identical copies ignored")} · {data.copies}</p>}
  </section>;
}

export default function ShiftDesk({ l, close }: { l: Label; close: () => void }) {
  const [data, show] = useState<Shift | null>(null);
  const [earlier, remember] = useState<Crosscheck>();
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [form, setForm] = useState<"receive" | "supply" | null>(null);
  const [writing, setWriting] = useState(false);
  const active = useRef<AbortController | null>(null);
  const area = useRef<HTMLElement>(null);
  const example = data && [firstExample, fullExample].includes(data.pin);

  async function run(build: () => Promise<ShiftInput>) {
    active.current?.abort();
    const task = active.current = new AbortController();
    warn(""); wait(true);
    const timer = window.setTimeout(() => task.abort(), 10000);
    try {
      const body = await build();
      const next = await checkedShift(body, await request(body, task.signal));
      if (active.current !== task) return;
      show(next); setForm(null);
      requestAnimationFrame(() => {
        if (active.current !== task) return;
        const review = body.op === "shift_review_example" && area.current?.querySelector<HTMLElement>(".sh-review > summary");
        if (review) review.focus({ preventScroll: true });
        (review || area.current)?.scrollIntoView({ block: "start" });
      });
    } catch (err) {
      if (active.current === task) warn(shiftError(err, l));
    } finally {
      window.clearTimeout(timer);
      if (active.current === task) wait(false);
    }
  }

  const replay = () => void run(async () => ({ op: "shift_example" }));
  useEffect(() => {
    const timer = window.setTimeout(replay, 0);
    area.current?.focus({ preventScroll: true });
    area.current?.scrollIntoView({ block: "start" });
    return () => { window.clearTimeout(timer); active.current?.abort(); active.current = null; };
  }, []);
  return <section className="iq-desk sh-desk" id="shift-desk" tabIndex={-1} ref={area} aria-labelledby="sh-heading">
    <div className="iq-head">
      <h2 id="sh-heading">{l("多笔交接", "Shift handoff")}</h2>
      <div className="sh-actions">
        <button type="button" data-action="worksheet" onClick={() => setWriting(true)}>{l("独立填表", "Fill worksheet")}</button>
        <button type="button" disabled={busy} onClick={replay}>{l("重看样例", "Reset sample")}</button>
        <button type="button" className="sh-primary" data-action="open" disabled={busy} aria-expanded={!!form}
          onClick={() => { setForm(form ? null : "receive"); warn(""); }}>
          {form ? l("收起表单", "Hide form") : l("收发文件", "Exchange files")}</button>
      </div>
    </div>
    {writing && <ShiftWorksheet l={l} close={() => setWriting(false)} />}
    {form && <ShiftTransfer key={form} initial={form} data={data} busy={busy} submit={run} clear={() => warn("")} l={l} />}
    <div role="status">{busy ? l("正在本机逐份复算…", "Rechecking each ticket…") : null}</div>
    {error && <p role="alert">{error} {data && l("下方保留上次核对结果。", "The previous batch is still shown.")}</p>}
    {data && <>
      <p className="sh-note">{example
        ? l("合成样例 · 前两份保留了实测第 38、42 笔的回滚误判。", "Sample · Tickets 1 and 2 preserve the incorrect rollback proposals from trials 38 and 42.")
        : data.pin === reviewExample
        ? l("补查练习 · 10 笔合成请求。到下方复查回滚建议，比较两种补查。", "Review exercise · 10 synthetic requests. Compare both follow-ups in the rollback check below.")
        : l("当前显示本机工单。", "Showing local tickets.")}
        {" "}{l("只读复算，无新模型调用。", "Read-only. No new model calls.")}</p>
      {example && !form && <div className="sh-actions sh-practice">
        <button type="button" data-action="review-example" disabled={busy}
          onClick={() => void run(async () => ({ op: "shift_review_example" }))}>
          {l("换个练习，找出两笔 1 分钱差额", "Switch to the one-cent exercise")}</button>
      </div>}
      <Overview data={data} l={l} busy={busy} finish={() => void run(async () => ({ op: "shift_finish", ...pinned(data) }))}
        supply={() => { setForm("supply"); warn(""); area.current?.scrollIntoView({ block: "start" }); }} />
      <ShiftDownloads data={data} l={l} />
      <ShiftCoverage key={"coverage-" + data.pin} data={data} l={l} earlier={earlier} remember={remember} />
      <ShiftSupplement key={"supplement-" + data.pin} data={data} l={l} busy={busy} submit={build => void run(build)} />
      {!!data.report.cases.length && <Queue data={data} l={l} key={data.pin + (data.changes?.before_sha256 ?? "")} />}
      <p className="sh-note">{l("只核对清单内的合成材料。指纹不证明签发人身份，核验不授权重发。", "Synthetic files within this register only. Digests do not prove who issued a file. No retry authority.")}</p>
    </>}
    <button type="button" className="iq-close" onClick={close}>{l("关闭并返回入口", "Close and return")}</button>
  </section>;
}
