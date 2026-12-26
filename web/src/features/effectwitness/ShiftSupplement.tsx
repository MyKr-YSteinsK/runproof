import { useEffect, useMemo, useRef, useState } from "react";
import { pinPattern, sha, type Label } from "./inquiryTicket";
import { download, DownloadTicket } from "./ShiftEvidence";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { envelope, maxBatch, maxFiles, maxInputs, pinned, readText, request, requireMatch, type Result, type Shift, type ShiftInput } from "./shiftFiles";
import { shiftError } from "./shiftWords";
import { checkedSplit, RevisionConflictNotice, ShiftSplit, SplitRevisionConflict, type SplitView } from "./ShiftSplit";
import { locateSavedInputs, maxSplitRecord, type SavedInputs } from "./shiftResumeFiles";
import { custodianNote, needLabels, type EvidenceNeed } from "./shiftCustodian";

const requestable = new Set(["NO_READBACK", "NO_CLOSURE", "WRONG_STATE", "NO_RECEIPT_INDEX",
  "WRONG_REQUEST", "NO_RECEIPT", "MISSING_ORIGINAL", "WRONG_EXPORT"]);
const orderLimit = 16000;
type Order = { cases: { case: string; tickets: { slot: number; needs: EvidenceNeed[] }[] }[] };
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
      const entries = data.packets[item.slot - 1]!.entries;
      const prefix = item.slot + "." + entries.length + ".";
      for (const n of item.needs) requireMatch(exactKeys(n, ["kind", "at"]) && Object.hasOwn(needLabels, n.kind)
        && (n.kind !== "original" || pinPattern.test(entries.at(-1)!.source.original_sha256 ?? ""))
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
  const [savedFiles, setSavedFiles] = useState<File[]>([]);
  const savedInput = useRef<HTMLInputElement>(null);
  const [recordPin, setRecordPin] = useState("");
  const search = useMemo(() => ({ resumeMode, savedFiles, recordPin,
    scope: { batch: data.pin, register: data.scopePin, request: pin } }),
  [resumeMode, savedFiles, recordPin, data.pin, data.scopePin, pin]);
  const [located, setLocated] = useState<{ search: typeof search; result: SavedInputs }>();
  const saved = located?.search === search ? located.result : undefined;
  const [tickets, setTickets] = useState<File[]>([]);
  const [pins, setPins] = useState<string[]>([]);
  const ticketInput = useRef<HTMLInputElement>(null);
  const [error, warn] = useState<string | SplitRevisionConflict>("");
  const [reading, wait] = useState(false);
  const [split, showSplit] = useState<SplitView>();
  const [splitting, waitSplit] = useState(false);
  const active = useRef<AbortController | null>(null);
  const splitTask = useRef<AbortController | null>(null);
  useEffect(() => () => {
    active.current?.abort(); active.current = null;
    splitTask.current?.abort(); splitTask.current = null;
  }, []);
  useEffect(() => {
    if (!search.resumeMode || !pinPattern.test(search.recordPin) || !search.savedFiles.length) return;
    const task = new AbortController();
    void locateSavedInputs(search.savedFiles, search.recordPin, search.scope, task.signal).then(result => {
      if (result && !task.signal.aborted) setLocated({ search, result });
    });
    return () => task.abort();
  }, [search]);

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
    async function readSaved(file: File, limit: number, expected: string, label: string) {
      try {
        return await readText(file, limit, expected);
      } catch (e) {
        if (splitTask.current === task) {
          setSavedFiles(files => files.filter(f => f !== file));
          if (savedInput.current) savedInput.current.value = "";
          warn(label + " · " + shiftError(e, l));
        }
      }
    }
    try {
      const body = { ...await acceptance(), op: resumeMode ? "shift_resume_split" : "shift_split_evidence" };
      if (resumeMode) {
        if (!saved?.record || !saved.supplement || !saved.supplementPin) return;
        body.prior_record = await readSaved(saved.record.file, maxSplitRecord, recordPin, l("上一班核对记录", "Earlier verification record"));
        if (!body.prior_record || splitTask.current !== task) return;
        body.prior_record_pin = recordPin;
        body.prior = await readSaved(saved.supplement.file, maxBatch, saved.supplementPin, l("上一班补件包", "Earlier supplement batch"));
        if (!body.prior) return;
      }
      if (splitTask.current !== task) return;
      const result = await checkedSplit(data, body, await request(body, task.signal));
      if (splitTask.current === task) showSplit(result);
    } catch (e) {
      if (splitTask.current === task) warn(e instanceof SplitRevisionConflict ? e
        : resumeMode && e instanceof Error && ["REQUEST_TOO_LARGE", "RESPONSE_TOO_LARGE"].includes(e.message)
        ? l("文件超过网页核对上限。请在终端用 split-evidence --resume 续接。",
          "These files exceed the browser limit. Run split-evidence --resume in a terminal.")
        : shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (splitTask.current === task) waitSplit(false);
    }
  }

  const ready = file && pinPattern.test(pin) && pins.every(p => pinPattern.test(p))
    && (resumeMode ? saved?.record && saved.supplement : tickets.length > 0);
  const copies = (saved?.record?.copies ?? 1) - 1 + (saved?.supplement?.copies ?? 1) - 1;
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
    {typeof error === "string" && error && <p role="alert">{error}</p>}
    {output && <div className="sh-outcome sh-order">
      <p role="status">{l("索取单已核对。展开每条缺件，复制给有权查看材料的保管人。",
        "Request verified. Open each missing item and copy its instructions for the authorized custodian.")}</p>
      {output.order.cases.flatMap(row => row.tickets.flatMap(t => t.needs.map(need => {
        const { request, original_sha256 } = data.packets[t.slot - 1]!.entries.at(-1)!.source;
        const note = custodianNote({ name: row.case, slot: t.slot, need, domain: request.kind,
          ticketPin: data.register.tickets[t.slot - 1], originalPin: original_sha256, orderPin: output.pin }, l);
        return <details key={output.pin + row.case + t.slot + need.kind} data-order-case={row.case}
          data-need={need.kind} data-contact={note.contact}>
          <summary>
            <strong>{row.case} · {note.material}</strong>
            <span>{l("建议联系", "Suggested contact")} {note.role} · {need.at.join(" / ")}</span>
          </summary>
          <CopyVerificationCommand label={l} command={note.text} previewAfterButton
            copyLabel={l("复制这条补件说明", "Copy this evidence request")}
            copiedLabel={l("已复制补件说明。", "Evidence request copied.")}
            unavailableLabel={l("可选中下方文字手动复制。", "Select the text below to copy it manually.")}>
            <DownloadTicket data={data} slot={t.slot} l={l} />
          </CopyVerificationCommand>
        </details>;
      })))}
      <p>{l("同一工单涉及多人时，先汇总材料，再由一人沿现有版本追加修订。",
        "When several custodians hold evidence for one ticket, gather it before one maintainer appends a revision.")}</p>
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
          clearSplit(); setResumeMode(e.target.checked); setSavedFiles([]); setRecordPin(""); setLocated(undefined);
        }} />{l("接续上一班已保存的补件", "Resume from saved supplements")}</label>
      </div>
      {resumeMode && <>
        <label>{l("另行取得的旧记录 SHA-256", "Independently received earlier record SHA-256")}<input name="prior-split-pin" value={recordPin} spellCheck={false}
          onChange={e => { clearSplit(); setRecordPin(e.target.value.trim().toLowerCase()); }} /></label>
        <label>{l("添加上一班的文件（可分次选择）", "Add earlier files (you can select more later)")}
          <input ref={savedInput} name="prior-split-files" type="file" multiple accept=".json" onChange={e => {
            const picked = Array.from(e.target.files ?? []);
            if (!picked.length) return;
            clearSplit();
            if (picked.length + savedFiles.length > maxFiles) {
              e.target.value = "";
              warn(l("这次选择未加入。最多保留 24 份候选文件，请清空后分批核对。",
                "This selection was not added. Clear the list to check at most 24 candidates at a time."));
            } else setSavedFiles([...savedFiles, ...picked]);
          }} /></label>
        {!!savedFiles.length && <button data-action="clear-prior-files" type="button" onClick={() => {
          clearSplit(); setSavedFiles([]); setLocated(undefined);
          if (savedInput.current) savedInput.current.value = "";
        }}>{l("清空候选（已添加 " + savedFiles.length + " 份）", "Clear candidates (" + savedFiles.length + " added)")}</button>}
        <div className="sh-resume-files" role="status">
          {!pinPattern.test(recordPin) ? <p>{l("请填交班人通过可信渠道另行提供的旧记录指纹。",
            "Enter the earlier record digest that the sender supplied through a trusted channel.")}</p>
            : !saved && savedFiles.length ? <p>{l("正在本机匹配文件…", "Matching files locally…")}</p>
            : !saved?.record ? <p>{l("缺少上一班核对记录。请找回与下列指纹一致的文件。",
              "Missing earlier verification record. Find the file matching this digest.")} <code data-expected="prior-record">{recordPin}</code></p>
            : <>
              <p>{l("找到匹配的旧记录", "Earlier record matched")} · <bdi>{saved.record.file.name}</bdi></p>
              {saved.badRecord === "format" && <p>{l("这份文件的字节匹配，但内容不是可识别的旧补件记录。请向交班人核对。",
                "The bytes match, but this is not a recognized supplement record. Check with the sender.")}</p>}
              {saved.badRecord === "scope" && <p>{l("旧记录对应另一份原交接包或索取单。请向交班人确认这次应使用的整套材料。",
                "The earlier record is for a different original batch or request. Confirm the set of files with the sender.")}</p>}
              {saved.supplementTooLarge && <p>{l("匹配的旧补件包超出核验上限。请向交班人确认原件。",
                "The matching supplement exceeds the verification limit. Check the original with the sender.")}</p>}
              {!saved.supplementTooLarge && saved.supplementPin && (saved.supplement
                ? <p>{l("找到匹配的旧补件包", "Earlier supplement batch matched")} · <bdi>{saved.supplement.file.name}</bdi></p>
                : <p>{l("缺少上一班补件包。请找回旧记录所列的这个文件。",
                  "Missing earlier supplement batch. Find the file listed by the earlier record.")} <code data-expected="prior-supplement">{saved.supplementPin}</code></p>)}
            </>}
          {saved?.supplement && (!file || !pinPattern.test(pin)) && <p>{l("继续前还需原索取单和它的独立指纹。",
            "The original request and its independent digest are also required to continue.")}</p>}
          {!!saved?.other && <p>{l("其他未匹配文件", "Other unmatched files")} · {saved.other}</p>}
          {!!saved?.unreadable && <p>{l("无法读取或超出文件限制", "Unreadable or outside file limits")} · {saved.unreadable}</p>}
          {!!copies && <p>{l("匹配文件的重复副本", "Identical copies of matched files")} · {copies}</p>}
        </div>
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
    {error instanceof SplitRevisionConflict && <RevisionConflictNotice conflict={error} l={l} />}
    {split && <ShiftSplit data={data} value={split} l={l} />}
  </details>;
}
