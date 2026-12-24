import { useEffect, useRef, useState } from "react";
import { formatValue, pinPattern, sha, words, type Label } from "./inquiryTicket";
import { readText } from "./shiftFiles";
import { complete, emptyReply, pointsFor, readSheet, restoreDraft, selectFact, type Answer, type Reply, type Worksheet } from "./worksheetModel";
import { download } from "./ShiftEvidence";
import { shiftError, term } from "./shiftWords";
import "./shift.css";

function factText(sheet: Worksheet, point: string, l: Label) {
  const [slot, rev, field] = point.split(".");
  const prefix = slot + "." + rev + ".";
  const req = sheet.facts[prefix + "request"] as { kind: string };
  const refund = req.kind === "refund";
  const value = sheet.facts[point];
  if (value === null) return l("无记录", "No record");
  if (field === "receipts") return l("共 " + value + " 行", value + " rows");
  if (field === "original" && typeof value === "object" && "file" in value && !("row" in value))
    return words(String(value.file), l);
  if (field === "proposal" && typeof value === "object" && "action" in value)
    return words(String(value.action), l);
  if (typeof value !== "object") return String(value);
  const row = ("row" in value ? value.row : value) as Record<string, unknown>;
  if (!row || typeof row.id !== "string") return JSON.stringify(value);
  const owner = l(refund ? "退款" : "保存", refund ? "Refund" : "Save") + " · " + row.id + " / " + row.target;
  if ("transaction" in row) return owner + " · " + words(String(row.transaction), l) + " · "
    + formatValue(Number(row.before), refund) + " → " + formatValue(Number(row.current), refund);
  return owner + " · " + formatValue(Number(row.value), refund) + (row.ref ? " · " + row.ref : "");
}

function Editor({ sheet, initial, l }: { sheet: Worksheet; initial: Reply; l: Label }) {
  const [reply, fill] = useState(initial);
  const [index, setIndex] = useState(() => Math.max(0, initial.answers.findIndex(row => !complete(row))));
  const [others, include] = useState(false);
  const [saved, setSaved] = useState("");
  const [error, warn] = useState("");
  const revision = useRef(0);
  const current = sheet.cases[index];
  const row = reply.answers[index];
  const points = pointsFor(sheet, current, others);
  const answered = reply.answers.filter(complete).length;
  function edit(change: Partial<Answer>) {
    revision.current++;
    setSaved(""); warn("");
    fill({ ...reply, answers: reply.answers.map((r, i) => i === index ? { ...r, ...change } : r) });
  }
  async function save() {
    const rev = revision.current;
    const raw = JSON.stringify(reply);
    if (raw.length > 96 * 1024) { warn(l("引用过多。请只引用判断所需的位置。", "Too many citations. Keep only necessary positions.")); return; }
    const pin = await sha(raw);
    if (rev !== revision.current) return;
    download(raw, answered === sheet.cases.length ? "answer" : "draft", pin);
    setSaved(pin);
  }
  return <>
    <p>{l("核对请求号、对象和数值。先选结论，再勾选支持它的原始字段。每笔都填完后把答卷交回原持有人核对。", "Compare request, target and value. Choose an outcome and cite supporting fields. Return the completed reply to the original holder.")}</p>
    {!!reply.missing.length && <p className="sh-gap">{l("缺少工单 ", "Missing files ")}{reply.missing.join(", ")}
      {l("。结论只适用于已收材料。", ". Findings cover received files only.")}</p>}
    <div className="sh-form">
      <label>{l("切换请求", "Request")} · {l("已填", "Filled")} {answered}/{sheet.cases.length}
        <select name="question" value={index} onChange={e => { setIndex(Number(e.target.value)); include(false); }}>
          {sheet.cases.map((c, i) => <option key={c.case} value={i}>
            {c.case} · {l("工单 ", "Tickets ")}{c.heads.join(", ")} {complete(reply.answers[i]) ? "✓" : ""}</option>)}
        </select></label>
      <label>{l("依据已收材料，这笔如何处理", "Disposition for the received evidence")}
        <select name="answer" value={row.status} onChange={e => edit({ status: e.target.value,
          findings: e.target.value === "manual_review" ? row.findings : [] })}>
          <option value="">{l("选择一项", "Choose one")}</option>
          {sheet.allowed_status.map(s => <option value={s} key={s}>{term(s, l)}</option>)}
        </select></label>
      {row.status === "manual_review" && <>
        <label>{l("添加疑点，可添加多项", "Add one or more findings")}
          <select name="issue" value="" onChange={e => {
            if (e.target.value) edit({ findings: [...row.findings, e.target.value] });
          }}>
            <option value="">{l("选择疑点", "Choose a finding")}</option>
            {sheet.allowed_findings.filter(s => !row.findings.includes(s)).map(s =>
              <option key={s} value={s}>{term(s, l)}</option>)}
          </select></label>
        <div className="sh-actions">{row.findings.map(s => <button type="button" key={s}
          onClick={() => edit({ findings: selectFact(row.findings, s) })}>{term(s, l)} ×</button>)}</div>
      </>}
    </div>
    <p>{l("只选必要依据。确认生效时引状态和对应回执，明确回滚时引状态和空列表，有矛盾时引出每个疑点的各方证据。", "Cite only what matters. For a confirmed effect use state and its receipt, for rollback use state and the empty list. For conflicts cite all sides of each finding.")}</p>
    <details><summary>{l("查看本笔已选的证据位置", "Show selected positions")} · {row.citations.length}</summary>
      <code>{row.citations.join(" · ") || "—"}</code></details>
    <div key={row.case} className="sh-facts">
      {points.map(at => {
        const field = at.split(".")[2];
        const label = field.startsWith("row") ? l("回执行 ", "Receipt ") + field.slice(3) : term(field, l);
        return <div key={at}>
          <label>
            <input type="checkbox" name={at} checked={row.citations.includes(at)}
              onChange={() => edit({ citations: selectFact(row.citations, at) })} />
            <span><b>{label}</b> · <code>{at}</code><br />{factText(sheet, at, l)}</span>
          </label>
          <details><summary>{l("查看字段", "Raw field")}</summary><pre>{JSON.stringify(sheet.facts[at], null, 2)}</pre></details>
        </div>;
      })}
    </div>
    <div className="sh-actions">
      <button type="button" aria-pressed={others} onClick={() => include(!others)}>{others
        ? l("收起其他请求", "Hide other requests") : l("对照其他工单", "Compare other tickets")}</button>
      <button type="button" className="sh-primary" onClick={() => void save()}>
        {answered === sheet.cases.length ? l("下载答卷", "Download reply") : l("保存草稿", "Save draft")} · {answered}/{sheet.cases.length}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {saved && <p role="status">{answered === sheet.cases.length ? l("答卷", "Reply") : l("草稿", "Draft")} SHA-256 · <code>{saved}</code></p>}
  </>;
}

export function ShiftWorksheet({ l, close }: { l: Label; close: () => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const [file, choose] = useState<File>();
  const [pin, type] = useState("");
  const [sheet, setSheet] = useState<{ document: Worksheet; initial: Reply }>();
  const [draft, attach] = useState<File>();
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    const el = modal.current!;
    el.showModal();
    return () => el.close();
  }, []);
  async function open() {
    wait(true); warn("");
    try {
      const document = readSheet(await readText(file, 160 * 1024, pin));
      const initial = draft ? restoreDraft(document, await readText(draft, 96 * 1024)) : emptyReply(document);
      setSheet({ document, initial });
    }
    catch (e) { warn(shiftError(e, l)); }
    finally { wait(false); }
  }
  return <dialog className="sh-paper" ref={modal} aria-labelledby="paper-title" onCancel={close}>
    <div className="sh-line">
      <h2 id="paper-title">{l("独立填写核对表", "Independent worksheet")}</h2>
      <button type="button" onClick={close}>{l("关闭并清空", "Close and clear")}</button>
    </div>
    {!sheet ? <>
      <p>{l("只需核对表和另行保存的核对表指纹。填表在浏览器内完成，不上传文件。指纹不证明来源，原持有人仍须用交接包核对答卷。", "Use the worksheet and its separately saved digest. This editor runs in your browser. The holder must still check the reply against the original batch.")}</p>
      <div className="sh-form">
        <label>{l("核对表 JSON", "Worksheet JSON")}
          <input name="worksheet" type="file" disabled={busy} onChange={e => { choose(e.target.files?.[0]); warn(""); }} /></label>
        <label>{l("核对表 SHA-256", "Worksheet SHA-256")}
          <input name="worksheet-pin" type="text" spellCheck={false} disabled={busy}
            value={pin} onChange={e => { type(e.target.value.trim().toLowerCase()); warn(""); }} /></label>
        <label>{l("可选，继续自己的草稿或答卷", "Optional · resume your draft or reply")}
          <input name="draft" type="file" disabled={busy} onChange={e => { attach(e.target.files?.[0]); warn(""); }} /></label>
        <button type="button" className="sh-primary" disabled={busy || !file || !pinPattern.test(pin)}
          onClick={() => void open()}>{l("核对指纹并打开", "Check digest and open")}</button>
      </div>
      {error && <p role="alert">{error}</p>}
    </> : <Editor sheet={sheet.document} initial={sheet.initial} l={l} />}
  </dialog>;
}
