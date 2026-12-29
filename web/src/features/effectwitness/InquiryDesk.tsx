import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { InquiryEvidence } from "./InquiryEvidence";
import { ConfigOriginals } from "./ConfigOriginals";
import { ConfigConflict, configResult } from "./configInquiry";
import { endpoint, inputFor, matchRequest, pinPattern, verifiedResult, type FileMode, type Label, type Verified } from "./inquiryTicket";
import "./inquiry.css";

const ShiftDesk = lazy(() => import("./ShiftDesk"));
const RefundQuestion = lazy(() => import("./RefundQuestion"));
const Paper = lazy(() => import("./ShiftWorksheet").then(m => ({ default: m.ShiftWorksheet })));

const options = [
  ["wrong", "同额错单", "Same amount, other request"], ["missing", "缺原件，可补件", "Missing original"],
  ["reused", "回执号被共用", "Reused reference"], ["success", "已记账", "Refund booked"],
  ["rollback", "明确回滚", "Rollback"], ["conflict", "回滚与回执冲突", "Conflicting evidence"],
  ["multiple", "一单两张回执", "Two receipts"], ["copies", "相同副本", "Identical copies"],
  ["outage", "暂时不可读", "Readback failed"], ["wrong_state", "查错业务对象", "Wrong state"],
  ["later", "后续版本更高", "Newer version"], ["config_conflict", "配置证据冲突", "Conflicting save"],
  ["config", "配置已保存", "Saved configuration"], ["config_rollback", "配置回滚", "Save rolled back"],
  ["config_gap", "版本不一致", "Version mismatch"], ["unknown", "缺事务结果", "Unknown transaction"],
  ["replacement", "换过导出", "Different export"], ["restored", "原件已补齐", "Recovered original"],
  ["no_receipt", "回执列表为空", "Empty list"], ["no_index", "回执目录不可用", "Index unavailable"],
  ["wrong_value", "金额不同", "Wrong amount"], ["mixed", "混合回执", "Mixed receipts"],
];

function problem(error: unknown, l: Label) {
  const reason = error instanceof Error ? error.message : "";
  if (error instanceof ConfigConflict) {
    const location = error.against ? error.against + " ↔ " + error.slot : String(error.slot);
    const cause = reason === "VERSION_CONTENT_CONFLICT" ? l("版本相同，内容不同。", "Same version, different settings. ")
      : reason === "LOWER_VERSION" ? l("后一次版本更低。", "A later capture has a lower version. ")
      : l("原件互相矛盾。", "Conflicting originals. ");
    return l("快照 ", "Capture ") + location + " · " + (error.version ? "v" + error.version + " · " : "") + cause
      + l("保留原件，暂停写入，交原库维护者核对。", "Keep the files, pause writes and consult the custodian.");
  }
  if (reason === "PRIOR_SNAPSHOT_MISMATCH" || reason === "PRIOR_SNAPSHOT_REQUIRED")
    return l("原件与登记不符。请清空后重新选择意图和当时的快照。", "Clear the selection and choose the original intent and registered snapshots.");
  if (reason === "ORIGINALS_DIFFER")
    return l("材料与原工单不符。核对原库、请求号和当时的快照。", "The files do not match the ticket. Check the database, request and snapshots.");
  if (reason === "NO_NEW_EVIDENCE")
    return l("没有新增的可核对记录，保留原工单。", "No new evidence. Keep the original ticket.");
  if (reason === "WRONG_FILE" || reason === "NOT_THE_ORIGINAL")
    return l("指纹不一致。请找回登记的原始文件。", "Digest mismatch. Recover the registered file.");
  if (reason === "UNRELATED_RESPONSE")
    return l("返回的工单与本次选择不符，已停止。", "A different ticket was returned. Check stopped.");
  if (reason === "FILE_SIZE") return l("文件为空或超过大小限制。", "Empty or oversized file.");
  if (reason === "PRIOR_SAVE_CONFLICT")
    return l("原配置工单已有冲突。保留两份快照，在配置保存页连续核对并转人工。",
      "The earlier save is disputed. Keep both snapshots and review them together on the configuration page.");
  if (["DIFFERENT_REQUEST", "REPLACED_PIN", "REMOVED_ROWS", "ORIGIN_CHANGED", "REPLACED_TRANSACTION"].includes(reason))
    return l("新材料与原请求或既有证据冲突。请保留两份材料，转人工。", "Conflicting evidence. Keep both sources for human review.");
  if (reason === "UNAVAILABLE" || (error instanceof Error && error.name === "AbortError"))
    return l("本机核验器不可用。请确认从源码启动了本地工作台。", "Local verifier unavailable. Start the checkout workbench.");
  return l("核验未通过。请检查材料类型、原始文件和指纹。", "Check the input type, original file and digest.");
}

export function InquiryDesk({ label: l, pending }: { label: Label; pending: boolean }) {
  const [opened, setOpened] = useState(false);
  const [question, setQuestion] = useState(false);
  const questionEntry = useRef<HTMLButtonElement>(null);
  const [shift, setShift] = useState(false);
  const [worksheet, setWorksheet] = useState(false);
  const shiftEntry = useRef<HTMLButtonElement>(null);
  const [value, setValue] = useState<Verified | null>(null);
  const [group, setGroup] = useState("primary");
  const [example, setExample] = useState("wrong");
  const [loading, setLoading] = useState(false);
  const [alert, setAlert] = useState("");
  const [mode, setMode] = useState<FileMode>("check");
  const [pin, setPin] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const task = useRef<AbortController | null>(null);
  const area = useRef<HTMLElement>(null);
  const entry = useRef<HTMLButtonElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const addition = mode === "restore" || mode === "supplement";
  const current = value?.entries.at(-1);
  const registered = current?.source.original_sha256;
  const expected = mode === "restore" ? registered ?? "" : pin;
  useEffect(() => () => task.current?.abort(), []);
  useEffect(() => {
    if (current?.origin?.kind !== "config" || (!alert && !value?.observations)) return;
    // On a narrow screen the verdict can be several screens above the file picker.
    const message = area.current?.querySelector<HTMLElement>(alert ? ":scope > [role=alert]" : ".iq-disposition");
    message?.focus({ preventScroll: true });
    message?.scrollIntoView({ block: "nearest" });
  }, [current, alert, value?.observations]);

  function cancel() {
    task.current?.abort();
    task.current = null;
    setLoading(false);
    setAlert("");
  }

  function clearForm() {
    setFile(null);
    setPin("");
    if (fileInput.current) fileInput.current.value = "";
    setMode("check");
  }

  async function check(build: () => Promise<Record<string, unknown>>, keep = false) {
    cancel();
    if (!keep) setValue(null);
    const active = new AbortController();
    task.current = active;
    setLoading(true);
    const timer = window.setTimeout(() => active.abort(), 10000);
    try {
      const body = await build();
      if (task.current !== active) return;
      const response = await fetch(endpoint, { method: "POST", signal: active.signal,
        cache: "no-store", credentials: "omit", redirect: "error", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body) });
      if (!response.ok) throw Error("UNAVAILABLE");
      const payload = await response.json();
      const config = body.op === "config_append" || body.op === "config_recheck";
      const verified = config && value ? await configResult(payload, body, value)
        : await verifiedResult(payload, body.op === "check" ? String(body.pin) : undefined);
      if (!config) matchRequest(verified, body, value);
      if (task.current === active) {
        clearForm();
        setValue(verified);
      }
    } catch (err) {
      if (task.current === active) setAlert(problem(err, l) + (keep
        ? l(" 下方仍是补件前的判断。", " The previous decision is still shown.") : ""));
    } finally {
      window.clearTimeout(timer);
      if (task.current === active) setLoading(false);
    }
  }

  function replay(name: string, study: string) {
    setGroup(study);
    setExample(name);
    clearForm();
    void check(async () => ({ op: "recorded", case: name, group: study }));
  }

  function launchShift() {
    setQuestion(false);
    cancel();
    setValue(null);
    clearForm();
    setOpened(false);
    setShift(!shift);
    if (shift) shiftEntry.current?.focus();
  }

  function launch() {
    setQuestion(false);
    setShift(false);
    if (opened) {
      cancel();
      setValue(null);
      clearForm();
      setOpened(false);
      entry.current?.focus();
      return;
    }
    setOpened(true);
    replay("wrong", "primary");
    requestAnimationFrame(() => {
      area.current?.focus({ preventScroll: true });
      area.current?.scrollIntoView({ block: "start" });
    });
  }

  function toggleQuestion() {
    cancel();
    clearForm();
    setValue(null);
    setShift(false);
    setOpened(false);
    setQuestion(!question);
    if (question) questionEntry.current?.focus();
  }

  return <>
    <div className="iq-launch" aria-busy={pending}>
      <button type="button" disabled={pending} ref={entry} onClick={launch} aria-expanded={opened} aria-controls="iq-desk">
        {opened ? l("关闭调查", "Close desk") : l("调查退款或配置保存", "Investigate a refund or save")} <span aria-hidden="true">{opened ? "×" : "→"}</span>
      </button>
      <button type="button" disabled={pending} ref={shiftEntry} className="sh-launch" onClick={launchShift} aria-expanded={shift} aria-controls="shift-desk">
        {shift ? l("关闭交接", "Close handoff") : l("多笔交接", "Shift handoff")} <span aria-hidden="true">{shift ? "×" : "→"}</span>
      </button>
      <button type="button" disabled={pending} ref={questionEntry} className="sh-launch rq-launch" aria-expanded={question}
        aria-controls="rq-desk" onClick={toggleQuestion}>
        {question ? l("关闭查单", "Close lookup") : l("只收到交班话", "Start with a note")} <span aria-hidden="true">{question ? "×" : "→"}</span>
      </button>
      {!opened && !shift && !question && <button type="button" disabled={pending} className="sh-independent" aria-haspopup="dialog"
        onClick={() => setWorksheet(true)}>{l("只填核对表", "Worksheet only")}</button>}
      {!question && <span>{l("openJiuwen × DeepSeek 实测回放 · 可查新文件 · 本机只读", "Recorded openJiuwen × DeepSeek · Check local files · Read-only")}</span>}
    </div>
    {question && <Suspense fallback={<p role="status">{l("正在打开查单…", "Opening lookup…")}</p>}>
      <RefundQuestion l={l} close={toggleQuestion} />
    </Suspense>}
    {worksheet && <div className="iq-desk sh-desk sh-direct"><Suspense fallback={<p role="status">{l("打开核对表…", "Opening worksheet…")}</p>}>
      <Paper l={l} close={() => setWorksheet(false)} />
    </Suspense></div>}
    {shift && <Suspense fallback={<p role="status">{l("正在打开交接…", "Opening handoff…")}</p>}>
      <ShiftDesk l={l} close={launchShift} />
    </Suspense>}
    {opened && <section className="iq-desk" id="iq-desk" ref={area} tabIndex={-1} aria-labelledby="iq-heading">
      <div className="iq-head">
        <h2 id="iq-heading">{l("超时调查单", "Timeout investigation")}</h2>
        <span>{l("合成数据 · 无新模型调用", "Synthetic data · No new API calls")}</span>
      </div>
      <div className="iq-filter">
        <label>{l("实测样本", "Recorded case")}
          <select value={example} onChange={e => replay(e.target.value, group)}>
            {options.map(([key, zh, en]) => <option value={key} key={key}>{l(zh, en)}</option>)}
          </select></label>
        <label>{l("对照组", "Study arm")}
          <select value={group} onChange={e => replay(example, e.target.value)}>
            <option value="primary">{l("首轮 · 第一组", "First study · A")}</option>
            <option value="holdout">{l("首轮 · 留出组", "First study · B")}</option>
            <option value="original">{l("同题 · 原始输入", "Matched · Original")}</option>
            <option value="indexed">{l("同题 · 归属索引", "Matched · Row index")}</option>
          </select></label>
        <button type="button" onClick={() => replay(example, group)}>{l("重看样本", "Replay sample")}</button>
      </div>
      <details className="iq-import">
        <summary>{l("打开本机工单、查新材料或补件", "Open a ticket, inspect a source or add evidence")}</summary>
        <p>{l("只选脱敏的 RunProof 合成 JSON。文件发往本机核验器。工单上限 256 KiB，其他文件 64 KiB。", "Use sanitized RunProof JSON. Local verifier only. Tickets up to 256 KiB, other files 64 KiB.")}</p>
        <label>{l("文件用途", "Use file as")}
          <select value={mode} onChange={e => { cancel(); clearForm(); setMode(e.target.value as FileMode); }}>
            <option value="check">{l("复算工单", "Recheck ticket")}</option>
            <option value="source">{l("按需规则查新材料", "New adaptive inquiry")}</option>
            {registered && <option value="restore">{l("补回指定的原件", "Recover pinned original")}</option>}
            {current && !current.origin && <option value="supplement">{l("同笔请求补充读回", "Additional readback")}</option>}
          </select></label>
        <label>{l("选择文件", "Choose file")}
          <input ref={fileInput} type="file" accept=".json" onChange={e => { cancel(); setFile(e.target.files?.[0] ?? null); }} /></label>
        <label>{l("另行保留的 SHA-256", "Independently saved SHA-256")}
          <input type="text" value={expected} readOnly={mode === "restore"} spellCheck={false}
            onChange={e => { cancel(); setPin(e.target.value.trim().toLowerCase()); }} /></label>
        <button type="button" disabled={loading || !file || !pinPattern.test(expected) || (addition && !value)}
          onClick={() => file && void check(() => inputFor(file, expected, mode, value), addition)}>
          {l("核验选中文件", "Verify selected file")}</button>
      </details>
      {value?.study?.case === "missing" && <div className="iq-example">
        {(["replacement", "restored"] as const).map(variant =>
          <button type="button" key={variant} disabled={loading} onClick={() => void check(async () => ({
            op: "example_original", ticket: value.ticket, ticket_pin: value.pin, group, variant }), true)}>
            {variant === "restored" ? l("补回登记原件", "Restore original") : l("试用另一份导出", "Try a re-export")}</button>)}
      </div>}
      <div role="status">{loading ? l("正在本机复算证据…", "Rechecking locally…") :
        value && !value.study ? l("当前显示本机文件或补件后的判断。", "Showing a local file or revised decision.") : null}</div>
      {alert && <p role="alert" tabIndex={-1}>{alert}</p>}
      {value && <InquiryEvidence key={value.pin} data={value} label={l} onSelect={cancel}>
        {current?.origin?.kind === "config" && <ConfigOriginals
          data={value} label={l} busy={loading} cancel={() => {
            cancel();
            if (value.observations) setValue({ ...value, observations: undefined });
          }}
          submit={build => void check(build, true)} />}
      </InquiryEvidence>}
      <button type="button" className="iq-close" onClick={launch}>{l("关闭并返回入口", "Close and return")}</button>
    </section>}
  </>;
}
