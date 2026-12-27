import { useEffect, useRef, useState } from "react";

import { readPinnedFile } from "./configReceipt";
import { downloadEvidence } from "./evidenceDownload";
import { pinPattern, type Label } from "./inquiryTicket";

type Role = "ticket" | "events";
type Expected = Record<Role, string>;
type Attachment = { name: string; sha256: string; role?: Role; copyOf?: number; bytes?: ArrayBuffer };
const names = { ticket: "ticket.json", events: "events.jsonl" };
const roles = ["ticket", "events"] as const;
const limit = 12;

export async function receiveFiles(expected: Expected, old: readonly Attachment[], files: readonly File[]) {
  if (!roles.every(k => pinPattern.test(expected[k])) || expected.events === expected.ticket) throw Error("REFERENCE");
  if (!files.length || old.length + files.length > limit
      || files.some(f => !f.size || f.size > 256 * 1024)) throw Error("FILE_LIMIT");
  const result = [...old];
  for (const file of files) {
    const { bytes, sha256 } = await readPinnedFile(file);
    if (bytes.byteLength !== file.size) throw Error("FILE_CHANGED");
    const role = roles.find(k => expected[k] === sha256);
    const match = role ? result.findIndex(item => item.role === role) : -1;
    const copyOf = match >= 0 ? match + 1 : undefined;
    // Keep the exact accepted bytes for download. Never keep or offer an unrelated attachment.
    result.push({ name: file.name, sha256, role, copyOf, bytes: role && !copyOf ? bytes : undefined });
  }
  return result;
}

export default function RefundAttachments({ expected, l }: { expected: Expected; l: Label }) {
  const [files, setFiles] = useState<Attachment[]>([]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const epoch = useRef(0);
  useEffect(() => () => { epoch.current++; }, []);

  function clear() {
    epoch.current++;
    setFiles([]);
    setFailed(false);
    setBusy(false);
  }

  async function add(next: File[]) {
    if (!next.length) return;
    const id = ++epoch.current;
    setBusy(true);
    setFailed(false);
    try {
      const result = await receiveFiles(expected, files, next);
      if (epoch.current === id) setFiles(result);
    } catch {
      if (epoch.current === id) setFailed(true);
    } finally {
      if (epoch.current === id) setBusy(false);
    }
  }

  const matched = (k: Role) => files.find(item => item.role === k);
  const missing = roles.filter(k => !matched(k));
  const excluded = files.filter(item => !item.role).length;
  const roleLabel = (k: Role) => k === "ticket" ? l("原工单", "Ticket") : l("事件文件", "Event log");
  return <details className="rq-files">
    <summary>{l("从混放的附件里找这笔原件", "Find this pair in a pile of files")}</summary>
    <p>{l("只比对收到的文件。可改名、分次选择。附件留在浏览器，不要把本页生成的工单当作来件。",
      "Compare received files, in any order or name. Files stay in this browser. Do not count a regenerated ticket as a delivery.")}</p>
    <label>{l("选择或补交原件", "Select or add files")}
      <input type="file" multiple disabled={busy || files.length >= limit} onChange={event => {
        const incoming = Array.from(event.currentTarget.files ?? []);
        event.currentTarget.value = "";
        void add(incoming);
      }}/>
    </label>
    <small>{l("合计最多 12 份，每份不超过 256 KiB。", "Up to 12 files, 256 KiB each.")}</small>
    {failed && <p role="alert">{l("这批未加入。请检查文件数量、大小和可读性。此前的记录仍在。",
      "Nothing added. Check file count, size and readability. Earlier results are unchanged.")}</p>}
    <div className="rq-arrival" role="status" aria-live="polite">
      <strong>{busy ? l("正在核对…", "Checking…") : missing.length
        ? l(`已收 ${2 - missing.length} / 2 份原件`, `${2 - missing.length} of 2 originals found`)
        : l("原件收齐，保留原调查结论", "Pair complete. Keep the original decision.")}</strong>
      {excluded > 0 && <p className="rq-caution">{l(`另有 ${excluded} 份不符，请保留并单独核实。`,
        `${excluded} excluded. Keep these files for separate review.`)}</p>}
    </div>
    {roles.map(k => {
      const bytes = matched(k)?.bytes;
      return <div className="rq-file-role" key={k}>
        {bytes
          ? <button type="button" className={"rq-copy-" + k}
              onClick={() => downloadEvidence(bytes, names[k], k === "ticket" ? "application/json" : "application/x-ndjson")}>
              {l("保存收到的", "Save received ")}{roleLabel(k)}</button>
          : <b>{k === "ticket" ? l("请发起人提供原工单", "Ask the initiator for the ticket")
            : l("请运行保管人提供事件文件", "Ask the operator for the event log")}</b>}
        <code>{expected[k]}</code>
      </div>;
    })}
    {files.length > 0 && <ol>{files.map((file, i) => <li key={i} className={!file.role ? "rq-caution" : ""}>
      <bdi>{file.name}</bdi> · {file.role ? roleLabel(file.role) : l("与本笔不符", "Not a match")}
      {file.copyOf && l(`，与第 ${file.copyOf} 份相同`, `, same as file ${file.copyOf}`)}
    </li>)}</ol>}
    {(busy || files.length > 0) && <button type="button" className="rq-clear" onClick={clear}>
      {l("清空这批附件", "Clear these files")}</button>}
  </details>;
}
