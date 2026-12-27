import { useState } from "react";
import { configInput, pending, registered, type Capture } from "./configInquiry";
import { pinPattern, type Label, type Verified } from "./inquiryTicket";

type Props = {
  data: Verified;
  label: Label;
  busy: boolean;
  cancel: () => void;
  submit: (build: () => Promise<Record<string, unknown>>) => void;
};

function describe(row: Capture, l: Label) {
  if (row.reason === "READBACK_UNAVAILABLE") return l("当时没有快照。", "No capture was available.");
  const status = row.reason === "ORIGINAL_RECEIPT_MISSING" ? l("缺原回执。", "Original receipt missing. ")
    : row.status === "CONFIRMED_COMMITTED" ? l("原回执和历史一致。", "Receipt and history match. ")
    : row.status === "CONFIRMED_ROLLED_BACK" ? l("已核对回滚。", "Rollback verified. ")
    : l("需人工核对。", "Review needed. ");
  const match = row.settings === "BOTH" ? l("与起点和目标都相同", "Matches both the starting state and the target")
    : row.settings === "TARGET" ? l("与目标相同", "Matches the target")
    : row.settings === "BEFORE" ? l("与保存前相同", "Matches the starting state")
    : row.settings === "NEITHER" ? l("与起点和目标都不同", "Matches neither the starting state nor the target")
    : l("无法比较内容", "Contents cannot be compared");
  return status + (row.current_version ? "v" + row.current_version + " · " : "") + match;
}

export function ConfigOriginals({ data, label: l, busy, cancel, submit }: Props) {
  const captures = registered(data.entries);
  const latest = data.entries.at(-1)!.origin;
  const [files, setFiles] = useState<File[]>([]);
  const [reply, setReply] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const [append, setAppend] = useState(!pending(data) && latest?.kind === "config" &&
    ["ORIGINAL_RECEIPT_MISSING", "READBACK_UNAVAILABLE"].includes(latest.reason));
  if (latest?.kind !== "config") return null;
  const required = 1 + captures.length;
  const ready = files.length === required && (!append || (reply && pinPattern.test(pin)));
  const canAdd = data.entries.length < 6 && ["ORIGINAL_RECEIPT_MISSING", "READBACK_UNAVAILABLE",
    "ORIGINAL_RECEIPT_AND_HISTORY_MATCH"].includes(latest.reason);
  return <section className="iq-config">
    {data.observations && <div className="iq-checked" role="status">
      <h4>{l("已核对本次提供的原件", "Originals checked in this session")}</h4>
      <p>{l("内容按采集时的配置值和说明一起比较。", "Value and description are compared together at capture time.")}</p>
      <ol>{data.observations.map(row => <li key={row.revision}>{describe(row, l)}</li>)}</ol>
    </div>}
    <details open={pending(data) || (append && !data.observations)}>
      <summary>{l("核对保存原件或接收补件", "Check originals or add a capture")}</summary>
      <p>{captures.length ? l("向交班人取回意图和已登记的原快照。文件名可以不同，核验器按指纹和登记顺序核对。",
        "Recover the intent and registered captures from the sender. Digests and revision order determine the match.")
        : l("上次没有快照，只需向交班人取回保存意图。", "No prior capture. Only the save intent is needed from the sender.")}
        {l("每份至多 32 KiB，只送本机。", " Local only, 32 KiB per file.")}</p>
      <details className="iq-pins">
        <summary>{l("查看应有文件和指纹", "Expected files and digests")} · {required}</summary>
        <p>{l("保存意图", "Save intent")}<code>{latest.intent_sha256}</code></p>
        {captures.map(row => <p key={row.revision}>{l("快照", "Snapshot")} · {row.revision}<code>{row.pin}</code></p>)}
      </details>
      <label>{l("选择原件，可分次添加", "Select originals, together or in parts")}
        <input type="file" multiple accept=".json" onChange={e => {
          cancel();
          const additions = Array.from(e.target.files ?? []);
          setFiles(previous => [...previous, ...additions].slice(0, required + 1));
          e.target.value = "";
        }} />
      </label>
      <div className="iq-originals">
        <span>{l("已选原件", "Selected originals")} {files.length} / {required}</span>
        {!!files.length && <button type="button" onClick={() => { cancel(); setFiles([]); }}>
          {l("清空原件", "Clear originals")}</button>}
      </div>
      {files.length > required && <p role="alert">{l("原件过多，请清空后只选登记的文件。", "Too many files. Clear the list and select registered originals only.")}</p>}
      {canAdd && <label>{l("这次要做什么", "Choose a check")}
        <select value={append ? "append" : "recheck"} onChange={e => {
          cancel(); setReply(null); setPin(""); setAppend(e.target.value === "append");
        }}>
          <option value="recheck">{l("只核对现有工单", "Check the existing ticket")}</option>
          <option value="append">{l("追加保管人补查的快照", "Add the custodian’s new capture")}</option>
        </select>
      </label>}
      {append && <>
        <label>{l("原库保管人另交的快照", "New capture from the original custodian")}
          <input type="file" accept=".json" onChange={e => { cancel(); setPin(""); setReply(e.target.files?.[0] ?? null); }} />
        </label>
        <label>{l("另行取得的补件 SHA-256", "Independently received SHA-256 for the new capture")}
          <input type="text" autoComplete="off" spellCheck={false} value={pin}
            onChange={e => { cancel(); setPin(e.target.value.trim().toLowerCase()); }} />
        </label>
      </>}
      <button type="button" disabled={busy || !ready}
        onClick={() => submit(() => configInput(data, files, append && reply ? { file: reply, pin } : undefined))}>
        {append ? l("核对原件并接收补件", "Check originals and add capture") : l("按原件复核", "Recheck with originals")}
      </button>
    </details>
  </section>;
}
