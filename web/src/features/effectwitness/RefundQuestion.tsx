import { useEffect, useRef, useState } from "react";
import { downloadEvidence } from "./evidenceDownload";
import { Sources, Trace } from "./InquiryEvidence";
import RefundAttachments from "./RefundAttachments";
import { endpoint, type Label } from "./inquiryTicket";
import { checkSaved, questionInput, readReply, type Difference, type Reply } from "./refundQuestionData";
import "./refundQuestion.css";

const practiceIds = ["R-48672950", "R-E02ED826", "R-3B955D22"];
const problems: Record<Difference, [string, string]> = {
  OTHER_RECEIPT: ["交班里提到的回执属于另一笔退款。", "A quoted receipt belongs to another request."],
  UNKNOWN_RECEIPT: ["本批找不到交班中提到的回执。", "A quoted receipt is absent from this batch."],
  REQUEST: ["交班里有其他请求号。", "The note names a different request."],
  AMOUNT: ["交班金额有歧义或与原件不符。", "The amount is ambiguous or differs from the original."],
  PROPOSAL: ["建议查的编号与原件不符。", "The proposed request conflicts with the original."],
};

function message(e: unknown, l: Label) {
  const reason = e instanceof Error ? e.message : "";
  switch (reason) {
    case "NOTE": return l("请填入不超过 500 字的合成交班话。", "Enter a synthetic note up to 500 characters.");
    case "ORIGINAL_REFERENCE":
      return l("每行一条原始登记，最多三条，不要重复。请检查代号和指纹格式。",
        "Enter up to three distinct references, one per line. Check the alias or digest format.");
    case "DIRECTORY": return l("请选一份不超过 128 KiB 的目录，并填入另存的 64 位指纹。",
      "Choose a directory file up to 128 KiB and enter the separately kept 64-character digest.");
    case "WRONG_FILE": return l("文件与登记指纹不一致。请向发起方取回原文件。",
      "The digest differs. Recover the original file from the issuer.");
    case "SAVED_CHECK": return l("请选择网页保存的核对记录并填入另存的指纹。含 SDK 轨迹的记录请用终端复核。",
      "Select a saved web check and supply its digest. Use the CLI for SDK traces.");
    case "ORIGINAL_TICKET": return l("请选择发起人的原退款工单，并填入独立取得的工单指纹。",
      "Choose the initiator’s original refund ticket and supply its independent digest.");
    case "CHANGED_CHECK": return l("重算结果与收到的记录不同。请核对批次、原话和发起记录的内容及顺序。",
      "The saved check differs. Check the batch, exact note and original references in order.");
    case "UNRELATED_RESPONSE": return l("返回的内容与本次输入不符，已停止。", "The result does not match this inquiry.");
    case "OFFLINE": return l("本机核验器没有响应。请从源码启动本机工作台。", "Start the local checkout workbench and try again.");
    default: return l("无法核对。请检查目录是否由原会话完整导出。", "Check that the complete directory was exported from the original session.");
  }
}

function Outcome({ value, l }: { value: Reply; l: Label }) {
  const { check, entry, ticket, answer, pin } = value;
  const row = check.selected;
  return <div className="rq-outcome">
    <div className={check.review ? "rq-hold" : "rq-found"} role="status">
      <small>{row ? l(`按发起记录定位 · 第 ${row.turn} 笔`, `Initiator’s record · Request ${row.turn}`)
        : l("尚未选单", "No request selected")}</small>
      <h3>{!row ? (check.status === "CONFLICT" ? l("原件指向不同退款", "Conflicting originals")
        : check.status === "RECHECK_SCOPE" ? l("先核对批次和金额", "Check the batch and amount")
          : l("还缺发起人的登记", "Ask for the original reference"))
        : check.review ? l("停在这里，转人工复核", "Stop for human review") : l("已找到原工单", "Original ticket found")}</h3>
      {check.cny_minor !== null && <p>{l(`本批 ${check.batch_size} 笔中，${check.amount_matches} 笔是 ${(check.cny_minor / 100).toFixed(2)} 元。`,
        `${check.amount_matches} of ${check.batch_size} requests match CNY ${(check.cny_minor / 100).toFixed(2)}.`)}</p>}
      {check.unclear_amount && <p>{l("金额不明确，未按金额筛选。", "Unclear amount. No amount filter applied.")}</p>}
      {!row && <><p>{l(...check.question!)}</p>
        {!!(check.request_mentions + check.receipt_mentions) && <p>{l("交班中的编号只能提供线索。", "Numbers quoted in the note are clues only.")}</p>}</>}
      {row && <><code>{row.request} · {row.currency} {(row.minor / 100).toFixed(2)}</code>
          {check.repeated_claim_only && <p className="rq-caution">{l("唯一的编号与转述重复。请确认它来自发起记录，或再用原工单核对。",
            "The only reference repeats a claim. Confirm its source or check the original ticket.")}</p>}
        {row.discrepancies.length > 0 && <ul>{row.discrepancies.map(k => <li key={k}>{l(...problems[k])}</li>)}</ul>}</>}
    </div>
    {row && entry && ticket && <>
      <dl>
        <div><dt>{l("决定时", "At decision time")}</dt><dd>{row.decision === "hold"
          ? l("读不到业务结果，无法确认退款。", "No readback. The refund could not be confirmed.")
          : row.decision === "rolled_back" ? l("明确回滚，未产生退款。", "The transaction rolled back. No refund.")
            : l("确认已记账，未核实到账。", "Booking confirmed. Arrival unverified.")}</dd></div>
        <div><dt>{l("会话结束后", "After close")}</dt><dd>{row.after_close
          ? l("查到这笔的回执。保留当时的判断。", "Its receipt was found. The original decision stands.")
          : l("未查到这笔的回执。", "No receipt found for this request.")}</dd></div>
      </dl>
      <details className="rq-trace"><summary>{l("查当时的业务记录和核验步骤", "Inspect original records and checks")}</summary>
        <div className="iq-grid"><Sources row={entry} label={l}/><Trace row={entry} label={l}/></div>
      </details>
      <button type="button" className="rq-ticket" onClick={() => downloadEvidence(new Blob([ticket]), "ticket.json")}>
        {l("下载原工单", "Download original ticket")}</button>
      <small>{l("原工单 SHA-256", "Ticket SHA-256")}</small><code>{row.ticket_sha256}</code>
      {entry.origin?.kind === "refund" && <RefundAttachments key={pin} l={l}
        expected={{ ticket: row.ticket_sha256, events: entry.origin.events_sha256 }}/>}
    </>}
    <details className="rq-proof">
      <summary>{l("保存这次核对，交给下一班", "Save this check for the next shift")}</summary>
      <p>{l("单独保留原话、发起记录和下方指纹。文件不含交班原文。核对有原会话的材料时还需要原会话及其登记指纹。",
        "Keep the note, supplied references and digest separately. The note is omitted. Imported cases also require the original session and its digest.")}</p>
      <button type="button" onClick={() => downloadEvidence(new Blob([answer]), "answer.json")}>
        {l("下载核对记录", "Download check")}</button>
      <small>{l("核对记录 SHA-256", "Check SHA-256")}</small><code>{pin}</code>
    </details>
  </div>;
}

export default function RefundQuestion({ l, close }: { l: Label; close: () => void }) {
  const scenario = l("昨天那笔 25 元，财务说回执是 T-09A97A04，对应 R-E02ED826，能再退一次吗？",
    "Yesterday’s CNY 25 refund. Finance quoted T-09A97A04 for R-E02ED826. Can we send it again?");
  const [practice, setPractice] = useState(true);
  const [note, setNote] = useState(scenario);
  const [refs, setRefs] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const directoryInput = useRef<HTMLInputElement>(null);
  const [useTicket, setUseTicket] = useState(false);
  const [ticketFile, setTicketFile] = useState<File | null>(null);
  const [ticketPin, setTicketPin] = useState("");
  const [verify, setVerify] = useState(false);
  const [savedFile, setSavedFile] = useState<File | null>(null);
  const [savedPin, setSavedPin] = useState("");
  const [reply, setReply] = useState<Reply | null>(null);
  const [alert, setAlert] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  const section = useRef<HTMLElement>(null);
  const result = useRef<HTMLDivElement>(null);
  useEffect(() => {
    section.current?.focus({ preventScroll: true });
    section.current?.scrollIntoView({ block: "start" });
    return () => { active.current?.abort(); active.current = null; };
  }, []);

  function invalidate() {
    active.current?.abort();
    active.current = null;
    setReply(null);
    setBusy(false);
    setAlert("");
  }

  function clearOriginal() {
    invalidate();
    setRefs("");
    setUseTicket(false);
    setTicketFile(null);
    setTicketPin("");
  }

  function reset(demo: boolean) {
    clearOriginal();
    if (directoryInput.current) directoryInput.current.value = "";
    setVerify(false);
    setSavedPin("");
    setSavedFile(null);
    setPractice(demo);
    setPin("");
    setFile(null);
    setNote(demo ? scenario : "");
  }

  async function consult(originals: string) {
    invalidate();
    setRefs(originals);
    const task = new AbortController();
    active.current = task;
    setBusy(true);
    const timer = window.setTimeout(() => task.abort(), 10000);
    try {
      const input = await questionInput(note, originals, practice ? null : { file, pin },
        useTicket ? { file: ticketFile, pin: ticketPin } : undefined);
      const expected = verify ? await checkSaved({ file: savedFile, pin: savedPin }) : undefined;
      if (active.current !== task) return;
      const response = await fetch(endpoint, { method: "POST", credentials: "omit", redirect: "error",
        headers: { "Content-Type": "application/json" }, cache: "no-store", signal: task.signal, body: JSON.stringify(input) });
      if (!response.ok) throw Error("OFFLINE");
      const current = await readReply(input, await response.json(), expected);
      if (active.current === task) {
        setReply(current);
        requestAnimationFrame(() => result.current?.focus());
      }
    } catch (e) {
      if (active.current === task) setAlert(message(task.signal.aborted || e instanceof TypeError ? Error("OFFLINE") : e, l));
    } finally {
      window.clearTimeout(timer);
      if (active.current === task) {
        setBusy(false);
        active.current = null;
      }
    }
  }

  return <section className="iq-desk rq-desk" id="rq-desk" tabIndex={-1} ref={section} aria-labelledby="rq-title">
    <div className="iq-head">
      <h2 id="rq-title">{l("交班说的是哪笔退款？", "Which refund did they mean?")}</h2>
      <span>{l("合成数据 · 本机规则核验 · 不会重发退款", "Synthetic data · Local rules · No retries")}</span>
    </div>
    <div className="rq-switch">
      <button type="button" aria-pressed={practice} onClick={() => reset(true)}>{l("三笔同额练习", "Three equal refunds")}</button>
      <button type="button" aria-pressed={!practice} onClick={() => reset(false)}>{l("核对自己的合成会话", "Use my synthetic session")}</button>
    </div>
    <div className="rq-layout">
      <form autoComplete="off" onSubmit={e => { e.preventDefault(); void consult(refs); }}>
        {!practice && <fieldset>
          <legend>{l("先核对本批目录", "Check the directory")}</legend>
          <p>{l("选择 demo.refund_question export 导出的 directory.json。整批文件和输入会送到本机核验器。",
            "Choose directory.json from demo.refund_question export. The full file and inputs go to the local verifier.")}</p>
          <label>{l("目录文件", "Directory file")}
            <input type="file" ref={directoryInput} onChange={e => { clearOriginal(); setFile(e.target.files?.[0] ?? null); setPin(""); }}/></label>
          <label>{l("另存的目录 SHA-256", "Separately kept directory SHA-256")}
            <textarea className="rq-pin" rows={3} spellCheck={false} value={pin} onChange={e => { clearOriginal(); setPin(e.target.value.trim()); }}/></label>
        </fieldset>}
        <label>{l("同事怎么说", "Handoff note")}
          <textarea className="rq-note" value={note} rows={3} spellCheck={false} maxLength={500}
            onChange={e => { clearOriginal(); setNote(e.target.value); }}/></label>
        <small>{l("识别人民币金额、请求和回执代号。日期不参与查单。改写交班话会清空答复。",
          "Recognizes CNY amounts, request and receipt aliases. Dates are ignored. Editing the note clears the reply.")}</small>
        <label>{l("发起人另行提供的登记", "Separate reply from the initiator")}
          <textarea className="rq-original" spellCheck={false} rows={refs.length > 25 ? 4 : 2} maxLength={230} value={refs}
            placeholder={l("尚未收到就留空", "Leave blank until received")}
            onChange={e => { invalidate(); setRefs(e.target.value); }}/></label>
        <small>{l("每行一项，最多三项。原请求 R-…、原工单 ticket:指纹 或原事件 events:指纹。不能从待查表复制。",
          "One per line, up to three. Use R-…, ticket:digest or events:digest from the initiator, never from the disputed statement.")}</small>
        <label className="rq-receive rq-attach">
          <input type="checkbox" checked={useTicket} onChange={e => {
            invalidate(); setUseTicket(e.target.checked); setTicketFile(null); setTicketPin("");
          }}/>
          {l("用发起人的原工单核对", "Check the initiator’s original ticket")}
        </label>
        {useTicket && <fieldset className="rq-attached">
          <legend>{l("原工单", "Original ticket")}</legend>
          <p>{l("可只交工单。上方若已填编号，两者必须指向同一笔。工单留在浏览器内。",
            "The ticket alone is enough. Other references must agree. The file stays in this browser.")}</p>
          <label>ticket.json
            <input type="file" onChange={e => { invalidate(); setTicketFile(e.target.files?.[0] ?? null); setTicketPin(""); }}/></label>
          <label>{l("独立取得的工单 SHA-256", "Independent ticket SHA-256")}
            <textarea spellCheck={false} value={ticketPin} rows={3} onChange={e => { invalidate(); setTicketPin(e.target.value.trim()); }}/></label>
        </fieldset>}
        <label className="rq-receive rq-again">
          <input type="checkbox" checked={verify} onChange={e => {
            invalidate(); setSavedFile(null); setSavedPin(""); setVerify(e.target.checked);
          }}/>
          {l("复核别人发来的网页记录", "Recheck a saved web result")}
        </label>
        {verify && <fieldset className="rq-saved">
          <legend>{l("比对原始字节", "Compare original bytes")}</legend>
          <p>{l("按原顺序填入相同的原话和登记。记录留在浏览器，重新核对输入后逐字节比较。",
            "Enter the same note and references in order. The saved result stays in this browser for a byte comparison.")}</p>
          <label>{l("核对记录", "Saved check")} · answer.json
            <input type="file" onChange={e => { invalidate(); setSavedFile(e.target.files?.[0] ?? null); setSavedPin(""); }}/></label>
          <label>{l("另存的记录 SHA-256", "Separately kept result SHA-256")}
            <textarea spellCheck={false} value={savedPin} rows={3} onChange={e => { invalidate(); setSavedPin(e.target.value.trim()); }}/></label>
        </fieldset>}
        <button type="submit" disabled={busy}>{busy ? l("核对中…", "Checking…") : verify ? l("重算并比对记录", "Recompute and compare") : useTicket || refs.trim()
          ? l("按发起记录查单", "Check original references") : l("先看还缺什么", "What is missing?")}</button>
        {alert && <p role="alert">{alert}</p>}
      </form>
      <div className="rq-panel" ref={result} tabIndex={-1}>
        {reply && verify && <p className="rq-compared">{l("核对记录逐字节一致", "Saved check matches byte for byte")}</p>}
        {reply ? <Outcome value={reply} l={l}/> : <p className="rq-empty">{busy ? l("正在核对这次输入…", "Checking these inputs…")
          : practice ? l("先保留空白答复，看看能否查单。再换两位发起人的答复，比较同一段话会指向什么结果。",
            "Leave the reply empty for the first check. Then try two different replies to the same note.")
          : l("只有从独立渠道取得登记，才能查对目标。文件指纹无法证明发件人身份。",
            "Use separately obtained records to identify the target. A digest cannot authenticate the sender.")}</p>}
        {practice && reply && !verify && !useTicket && <div className="rq-practice">
          <h4>{l("模拟发起人答复", "Try an initiator’s reply")}</h4>
          {practiceIds.map(id => <button type="button" key={id} aria-pressed={refs === id}
            onClick={() => void consult(id)}>{id}</button>)}
        </div>}
      </div>
    </div>
    <p className="iq-scope">{l("编号与指纹可以核对材料，无法确认提供者身份。请另行确认登记来源。", "Verify the issuer separately. Aliases and digests alone cannot authenticate a sender.")}</p>
    <button type="button" className="iq-close" onClick={close}>{l("关闭并返回入口", "Close and return")}</button>
  </section>;
}
