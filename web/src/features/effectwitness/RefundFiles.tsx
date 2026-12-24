import { useEffect, useRef, useState } from "react";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { downloadEvidence } from "./evidenceDownload";
import type { Position } from "./refundAuditModel";
import { matchOriginals, originalName, pairCommand, witnessPins, type Originals } from "./refundOriginals";

type Label = (cn: string, en: string) => string;

export function OriginalPicker({ rows, onSelect, l }: {
  rows: Position[]; onSelect: (files?: Originals) => void; l: Label;
}) {
  const generation = useRef(0);
  useEffect(() => () => { generation.current++; }, []);
  const [status, setStatus] = useState("");
  async function select(input: HTMLInputElement) {
    const id = ++generation.current;
    onSelect();
    const files = Array.from(input.files ?? []);
    input.value = "";
    setStatus(l("正在核对原件…", "Checking files…"));
    try {
      const result = await matchOriginals(files, rows, () => generation.current === id);
      if (generation.current === id) {
        onSelect(result);
        setStatus(l("全卷匹配 " + result.files.size + " 份 · 副本 " + result.copies + " · 未采用 " + result.ignored,
          "Matched across questions " + result.files.size + " · Copies " + result.copies + " · Ignored " + result.ignored)
          + l(" · 报告列出的原件还缺 ", " · Listed originals missing ") + result.missing);
      }
    } catch {
      if (generation.current === id) setStatus(l("无法核对，请重新选择最多 560 份可读文件。",
        "Choose up to 560 readable files and try again."));
    }
  }
  return <fieldset className="wb-originals">
    <legend>{l("按题找回原件", "Find originals by question")}</legend>
    <p>{l("选择 evidence 目录或一组文件。每次重新选择会替换上一批。仅在本机按指纹匹配，跳过空文件和超过 64 KiB 的文件。",
      "Select the evidence folder or individual files. Each selection replaces the last. Matching is local. Empty files and files over 64 KiB are ignored.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("选择原件目录", "Evidence folder")}
        <input type="file" multiple ref={node => node?.setAttribute("webkitdirectory", "")} onChange={e => select(e.target)} /></label>
      <label>{l("选择原件文件", "Individual originals")}
        <input type="file" multiple onChange={e => select(e.target)} /></label>
    </div>
    <p role="status">{status}</p>
    <p>{l("展开题目，把调查和原凭证下载到同一空目录，保留文件名。用下方命令独立核验。配对通过只说明执行记录相符，争议仍需处理。",
      "Open a question. Download both files to one empty folder and keep their names. Run the command below. A matching session does not resolve the dispute.")}</p>
  </fieldset>;
}

export function MissingOriginals({ row, files, l }: { row: Position; files: Originals; l: Label }) {
  const missing = row.observations.filter(o => !files.files.has(o.sha256)).length;
  const witnesses = witnessPins(row);
  const absent = witnesses.filter(pin => !files.files.has(pin)).length;
  return <strong className="wb-missing">
    {!row.observations.length && l(" · 清单无调查", " · No investigation listed")}
    {!witnesses.length && l(" · 清单无原凭证", " · No Witness listed")}
    {missing > 0 && l(" · 缺调查 ", " · Missing investigations ") + missing}
    {absent > 0 && l(" · 缺原凭证 ", " · Missing Witness files ") + absent}
  </strong>;
}

function OriginalFile({ pin, witness, files, l }: { pin: string; witness: boolean; files: Originals; l: Label }) {
  const file = files.files.get(pin);
  if (!file) return <p>{witness ? l("未找到原凭证", "Witness not found") : l("未找到这份调查", "Investigation not found")}</p>;
  return <p><button type="button" onClick={() => downloadEvidence(file.bytes, originalName(pin, witness))}>
    {witness ? l("下载原凭证", "Download Witness") : l("下载这份调查", "Download investigation")}
  </button> <bdi>{file.name}</bdi></p>;
}

export function WitnessFiles({ row, files, l }: { row: Position; files?: Originals; l: Label }) {
  if (!row.witnesses) return null;
  return <div className="wb-refund-witness">
    {(["before", "review"] as const).map(side => {
      const pin = row.witnesses?.[side];
      if (pin === undefined) return null;
      return <p key={side} data-witness={pin ?? undefined} tabIndex={-1}>{side === "before" ? l("初查", "Before") : l("复查", "Review")} Witness ·{" "}
        {pin ? <code>{pin}</code> : l("清单未列出", "Not listed")}</p>;
    })}
    {files && witnessPins(row).map(pin => <div key={pin}>
      {witnessPins(row).length > 1 && <code>{pin}</code>}
      <OriginalFile pin={pin} witness files={files} l={l} />
    </div>)}
  </div>;
}

export function InvestigationFile({ row, pin, files, zh, l }: {
  row: Position; pin: string; files: Originals; zh: boolean; l: Label;
}) {
  return <div className="wb-refund-file">
    <OriginalFile pin={pin} witness={false} files={files} l={l} />
    {witnessPins(row).map(witness => {
      const command = pairCommand(row, pin, witness, files, zh);
      return command && <details key={command}>
        <summary>{l("独立核验这对原件", "Verify this pair independently")}
          {witnessPins(row).length > 1 && <code> · {witness}</code>}</summary>
        <CopyVerificationCommand command={command} label={l} previewAfterButton
          copyLabel={l("复制配对核验命令", "Copy pair verification command")} />
      </details>;
    })}
  </div>;
}
