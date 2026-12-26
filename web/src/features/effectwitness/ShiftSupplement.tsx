import { useEffect, useRef, useState } from "react";
import { pinPattern, sha, type Label } from "./inquiryTicket";
import { download } from "./ShiftEvidence";
import { envelope, maxBatch, maxFiles, maxInputs, pinned, readText, request, requireMatch, type Result, type Shift, type ShiftInput } from "./shiftFiles";
import { shiftError } from "./shiftWords";
import { checkedSplit, ShiftSplit, type SplitView } from "./ShiftSplit";

const needs = {
  state: ["事务结果", "Transaction outcome"],
  receipts: ["本笔匹配的回执", "Receipt for this request"],
  original: ["登记原件", "Registered original"],
} as const;
const requestable = new Set(["NO_READBACK", "NO_CLOSURE", "WRONG_STATE", "NO_RECEIPT_INDEX",
  "WRONG_REQUEST", "NO_RECEIPT", "MISSING_ORIGINAL", "WRONG_EXPORT"]);
const orderLimit = 16000;
type Order = { cases: { case: string; tickets: { slot: number; needs: { kind: keyof typeof needs; at: string[] }[] }[] }[] };
type Props = { data: Shift; l: Label; busy: boolean; submit: (build: () => Promise<ShiftInput>) => void };

function exactKeys(value: object, keys: string[]) {
  return Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
}

function readOrder(data: Shift, raw: string, selections?: string[]): Order {
  const order = JSON.parse(raw);
  requireMatch(exactKeys(order, ["format", "batch_sha256", "register_sha256", "cases", "writes_authorized"])
    && order.format === "runproof-shift-evidence-request/v1" && order.batch_sha256 === data.pin
    && order.register_sha256 === data.scopePin && order.writes_authorized === false
    && Array.isArray(order.cases) && order.cases.length > 0 && order.cases.length <= maxFiles);
  const remaining = new Set(selections ?? data.report.cases.map(c => "Q" + c.slots[0]));
  for (const row of order.cases as Order["cases"]) {
    const owner = data.report.cases.find(c => "Q" + c.slots[0] === row.case);
    requireMatch(owner && exactKeys(row, ["case", "tickets"]) && remaining.delete(row.case)
      && Array.isArray(row.tickets) && row.tickets.length > 0);
    const slots = new Set(owner.heads);
    for (const item of row.tickets) {
      requireMatch(exactKeys(item, ["slot", "needs"]) && slots.delete(item.slot)
        && Array.isArray(item.needs) && item.needs.length > 0);
      const prefix = item.slot + "." + data.packets[item.slot - 1]!.entries.length + ".";
      for (const n of item.needs) requireMatch(exactKeys(n, ["kind", "at"]) && Object.hasOwn(needs, n.kind)
        && Array.isArray(n.at) && n.at.length > 0 && n.at.every(p => p.startsWith(prefix)
          && /^(request|state|receipts|row[1-9][0-9]*|pin|original)$/.test(p.slice(prefix.length))));
    }
  }
  requireMatch(!selections || remaining.size === 0);
  return order;
}

export function ShiftSupplement({ data, l, busy, submit }: Props) {
  const candidates = data.report.cases.filter(row => row.findings.some(f => requestable.has(f.code)));
  const [selection, choose] = useState<string[]>([]);
  const [output, show] = useState<{ raw: string; pin: string; order: Order }>();
  const [file, select] = useState<File>();
  const [pin, setPin] = useState("");
  const [resumeMode, setResumeMode] = useState(false);
  const [previous, setPrevious] = useState<File>();
  const [record, setRecord] = useState<File>();
  const [recordPin, setRecordPin] = useState("");
  const [tickets, setTickets] = useState<File[]>([]);
  const [pins, setPins] = useState<string[]>([]);
  const ticketInput = useRef<HTMLInputElement>(null);
  const [error, warn] = useState("");
  const [reading, wait] = useState(false);
  const [split, showSplit] = useState<SplitView>();
  const [splitting, waitSplit] = useState(false);
  const active = useRef<AbortController | null>(null);
  const splitTask = useRef<AbortController | null>(null);
  useEffect(() => () => {
    active.current?.abort(); active.current = null;
    splitTask.current?.abort(); splitTask.current = null;
  }, []);

  function toggle(name: string) {
    active.current?.abort();
    active.current = null;
    wait(false); show(undefined); warn("");
    choose(old => old.includes(name) ? old.filter(x => x !== name) : [...old, name]);
  }

  async function prepare() {
    active.current?.abort();
    const task = active.current = new AbortController();
    const timer = window.setTimeout(() => task.abort(), 12000);
    show(undefined); warn(""); wait(true);
    try {
      const body = { op: "shift_request_evidence", ...pinned(data), selections: selection };
      const result = await envelope(body, await request(body, task.signal)) as Result & { order: string; order_pin: string };
      requireMatch(result.pin === data.pin && result.register_pin === data.scopePin && typeof result.order === "string"
        && result.order.length <= orderLimit && await sha(result.order) === result.order_pin);
      const order = readOrder(data, result.order, selection);
      if (active.current === task) show({ raw: result.order, pin: result.order_pin, order });
    } catch (e) {
      if (active.current === task) warn(shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (active.current === task) wait(false);
    }
  }

  async function acceptance(): Promise<ShiftInput> {
    const order = await readText(file, orderLimit, pin);
    readOrder(data, order);
    requireMatch(tickets.length <= maxFiles && tickets.reduce((sum, t) => sum + t.size, 0) <= maxInputs);
    const files = await Promise.all(tickets.map((t, i) => readText(t, maxInputs, pins[i])));
    return { op: "shift_accept_evidence", ...pinned(data), order, order_pin: pin, files, pins };
  }

  function clearSplit() {
    splitTask.current?.abort();
    splitTask.current = null;
    showSplit(undefined); waitSplit(false); warn("");
  }

  async function prepareSplit() {
    clearSplit();
    const task = splitTask.current = new AbortController();
    const timer = window.setTimeout(() => task.abort(), 12000);
    waitSplit(true);
    try {
      const body = { ...await acceptance(), op: resumeMode ? "shift_resume_split" : "shift_split_evidence" };
      if (resumeMode) {
        body.prior_record = await readText(record, 512 * 1024, recordPin);
        body.prior_record_pin = recordPin;
        body.prior = await readText(previous, maxBatch);
      }
      if (splitTask.current !== task) return;
      const result = await checkedSplit(data, body, await request(body, task.signal));
      if (splitTask.current === task) showSplit(result);
    } catch (e) {
      if (splitTask.current === task) warn(resumeMode && e instanceof Error && ["REQUEST_TOO_LARGE", "RESPONSE_TOO_LARGE"].includes(e.message)
        ? l("文件超过网页核对上限。请在终端用 split-evidence --resume 续接。",
          "These files exceed the browser limit. Run split-evidence --resume in a terminal.")
        : shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (splitTask.current === task) waitSplit(false);
    }
  }

  const ready = file && pinPattern.test(pin) && pins.every(p => pinPattern.test(p))
    && (resumeMode ? previous && record && pinPattern.test(recordPin) : tickets.length > 0);
  const complete = !data.report.missing.length;
  return <details className="sh-transfer sh-supplement">
    <summary>{l("按笔索取证据与核对补件", "Request evidence and check supplements")}</summary>
    <p>{l("索取单只列批次指纹、工单位置和所需原件类型。请另行提供索取单指纹。",
      "The request lists batch digests, ticket positions and evidence types. Share its digest separately.")}</p>
    {!!candidates.length && <fieldset>
      <legend>{l("选择需要补件的请求", "Choose requests missing evidence")}</legend>
      <div className="sh-actions">{candidates.map(c => {
        const id = "Q" + c.slots[0];
        return <label key={id}><input type="checkbox" checked={selection.includes(id)} onChange={() => toggle(id)} /> {id}</label>;
      })}</div>
      <button data-action="make-evidence-request" type="button" disabled={!selection.length || reading} onClick={() => void prepare()}>
        {l("核对并生成索取单", "Check and prepare request")}</button>
    </fieldset>}
    {error && <p role="alert">{error}</p>}
    {output && <div className="sh-outcome" role="status">
      <ul>{output.order.cases.flatMap(row => row.tickets.flatMap(t => t.needs.map(n =>
        <li key={row.case + t.slot + n.kind}>{row.case} · {l(needs[n.kind][0], needs[n.kind][1])} · {n.at.join(" / ")}</li>)))}</ul>
      <button type="button" data-action="download-evidence-request" onClick={() => download(output.raw, "request", output.pin)}>
        {l("下载索取单", "Download request")}</button>
      <p>SHA-256 <code data-pin="evidence-request">{output.pin}</code></p>
    </div>}
    {complete ? <fieldset disabled={busy || splitting}>
      <legend>{l("核对保管人交回的修订", "Check returned ticket revisions")}</legend>
      <label>{l("原索取单", "Original request")}<input name="supplement-request" type="file" accept=".json" onChange={e => {
        clearSplit(); select(e.target.files?.[0]);
      }} /></label>
      <label>{l("索取单 SHA-256", "Request SHA-256")}<input name="supplement-request-pin" value={pin} spellCheck={false}
        onChange={e => { clearSplit(); setPin(e.target.value.trim().toLowerCase()); }} /></label>
      <div className="sh-actions">
        <label><input name="resume-mode" type="checkbox" checked={resumeMode} onChange={e => {
          clearSplit(); setResumeMode(e.target.checked); setPrevious(undefined); setRecord(undefined); setRecordPin("");
        }} />{l("接续上一班已保存的补件", "Resume from saved supplements")}</label>
      </div>
      {resumeMode && <>
        <label>{l("上一班补件包", "Earlier supplement batch")}<input name="prior-supplement" type="file" accept=".json"
          onChange={e => { clearSplit(); setPrevious(e.target.files?.[0]); }} /></label>
        <label>{l("上一班核对记录", "Earlier verification record")}<input name="prior-split-record" type="file" accept=".json"
          onChange={e => { clearSplit(); setRecord(e.target.files?.[0]); }} /></label>
        <label>{l("旧记录 SHA-256", "Earlier record SHA-256")}<input name="prior-split-pin" value={recordPin} spellCheck={false}
          onChange={e => { clearSplit(); setRecordPin(e.target.value.trim().toLowerCase()); }} /></label>
      </>}
      <label>{l("补件工单", "Supplement tickets")}<input ref={ticketInput} name="supplement-tickets" type="file" multiple accept=".json" onChange={e => {
        clearSplit();
        const inputs = Array.from(e.target.files ?? []);
        if (inputs.length <= maxFiles) { setTickets(inputs); setPins(inputs.map(() => "")); warn(""); }
        else { setTickets([]); setPins([]); e.target.value = ""; warn(shiftError(Error("TOO_MANY_FILES"), l)); }
      }} /></label>
      {tickets.map((t, i) => <label key={i}><bdi>{t.name}</bdi> SHA-256<input name={"supplement-pin-" + i} value={pins[i]}
        spellCheck={false} onChange={e => {
          clearSplit(); setPins(pins.map((p, j) => i === j ? e.target.value.trim().toLowerCase() : p));
        }} /></label>)}
      <div className="sh-actions">
        {resumeMode && !!tickets.length && <button data-action="clear-resume-tickets" type="button" onClick={() => {
          clearSplit(); setTickets([]); setPins([]);
          if (ticketInput.current) ticketInput.current.value = "";
        }}>{l("清除本次新件", "Clear new tickets")}</button>}
        {!resumeMode && data.packets.length < maxFiles && <button type="button" data-action="accept-evidence" disabled={!ready}
          onClick={() => { clearSplit(); submit(acceptance); }}>
          {l("核对补件并重算待办", "Check supplements and recompute holds")}</button>}
        <button type="button" data-action={resumeMode ? "resume-evidence" : "split-evidence"} disabled={!ready} onClick={() => void prepareSplit()}>
          {resumeMode ? tickets.length ? l("续收新件并重算", "Continue with new tickets") : l("核对已存进度", "Verify saved progress")
            : l("生成补件包并核对两包", "Create supplement batch and check both")}</button>
      </div>
      {data.packets.length === maxFiles && <p>{l("原包已满。修订单独存放，两包一起复算。",
        "The original batch is full. Save revisions separately and check both batches together.")}</p>}
    </fieldset> : <p>{l("先补齐原清单中未收到的工单，再核对修订。",
      "Recover missing tickets from the original register before checking revisions.")}</p>}
    {splitting && <p role="status">{l("正在复算两包…", "Checking both batches…")}</p>}
    {split && <ShiftSplit data={data} value={split} l={l} />}
  </details>;
}
