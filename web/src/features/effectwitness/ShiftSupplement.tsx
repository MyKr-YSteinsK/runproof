import { useEffect, useRef, useState } from "react";
import { pinPattern, sha, type Label } from "./inquiryTicket";
import { download } from "./ShiftEvidence";
import { envelope, maxFiles, maxInputs, pinned, readText, request, requireMatch, type Result, type Shift, type ShiftInput } from "./shiftFiles";
import { shiftError } from "./shiftWords";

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
  const [tickets, setTickets] = useState<File[]>([]);
  const [pins, setPins] = useState<string[]>([]);
  const [error, warn] = useState("");
  const [reading, wait] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => { active.current?.abort(); active.current = null; }, []);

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

  const ready = file && pinPattern.test(pin) && tickets.length > 0 && pins.every(p => pinPattern.test(p));
  const room = !data.report.missing.length && data.packets.length < maxFiles;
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
    {room ? <fieldset disabled={busy}>
      <legend>{l("核对保管人交回的修订", "Check returned ticket revisions")}</legend>
      <label>{l("原索取单", "Original request")}<input name="supplement-request" type="file" accept=".json" onChange={e => select(e.target.files?.[0])} /></label>
      <label>{l("索取单 SHA-256", "Request SHA-256")}<input name="supplement-request-pin" value={pin} spellCheck={false}
        onChange={e => setPin(e.target.value.trim().toLowerCase())} /></label>
      <label>{l("补件工单", "Supplement tickets")}<input name="supplement-tickets" type="file" multiple accept=".json" onChange={e => {
        const inputs = Array.from(e.target.files ?? []);
        if (inputs.length <= maxFiles) { setTickets(inputs); setPins(inputs.map(() => "")); warn(""); }
        else { setTickets([]); setPins([]); e.target.value = ""; warn(shiftError(Error("TOO_MANY_FILES"), l)); }
      }} /></label>
      {tickets.map((t, i) => <label key={i}><bdi>{t.name}</bdi> SHA-256<input name={"supplement-pin-" + i} value={pins[i]}
        spellCheck={false} onChange={e => setPins(pins.map((p, j) => i === j ? e.target.value.trim().toLowerCase() : p))} /></label>)}
      <button type="button" data-action="accept-evidence" disabled={!ready} onClick={() => submit(acceptance)}>
        {l("核对补件并重算待办", "Check supplements and recompute holds")}</button>
    </fieldset> : <p>{l("登记修订需要完整交接包和可用位置。先补齐旧件，或请交班人另行整理分包。",
      "Registering revisions requires a complete batch with room. Recover missing files or ask the sender to prepare revised batches.")}</p>}
  </details>;
}
