import { useEffect, useState } from "react";
import { downloadEvidence } from "./evidenceDownload";
import { evidenceSha256 } from "./productLocalApi";

type Label = (cn: string, en: string) => string;

function HandoffFile({ text, prefix, label }: { text: string; prefix: string; label: Label }) {
  const [prepared, setPrepared] = useState<{ text: string; file: { sha256: string; bytes: ArrayBuffer } | null }>();

  useEffect(() => {
    const bytes = new TextEncoder().encode(text).buffer;
    let current = true;
    void evidenceSha256(bytes).then(sha256 => {
      if (current) setPrepared({ text, file: { sha256, bytes } });
    }, () => {
      if (current) setPrepared({ text, file: null });
    });
    return () => { current = false; };
  }, [text]);

  if (prepared?.text !== text) return <p role="status">{label("正在准备交接文件。", "Preparing the handoff file.")}</p>;
  const { file } = prepared;
  if (!file) return <p role="status">{label("暂时无法生成交接文件指纹。可复制交接说明。",
    "The handoff file fingerprint is unavailable. You can copy the summary.")}</p>;

  return <div className="ca-handoff-file">
    <button type="button" onClick={() => downloadEvidence(file.bytes, `${prefix}-${file.sha256.slice(0, 16)}-handoff.txt`,
      "text/plain;charset=utf-8")}>{label("下载交接说明", "Download handoff file")}</button>
    <p>{label("说明文件 SHA-256", "Handoff file SHA-256")} <code>{file.sha256}</code></p>
  </div>;
}

export function HandoffSummary({ title, text, label, filePrefix }: { title: string; text: string; label: Label; filePrefix?: string }) {
  const [result, setResult] = useState<{ text: string; status: "copied" | "unavailable" }>();

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setResult({ text: value, status: "copied" });
    } catch {
      setResult({ text: value, status: "unavailable" });
    }
  }

  return <details>
    <summary>{title}</summary>
    <pre>{text}</pre>
    <button type="button" onClick={() => void copy(text)}>{label("复制交接摘要", "Copy handoff summary")}</button>
    {filePrefix && <HandoffFile text={text} prefix={filePrefix} label={label} />}
    {result?.text === text && <p role="status">{result.status === "copied" ? label("已复制交接摘要。", "Handoff summary copied.")
      : label("无法访问剪贴板。请选中摘要并手动复制。", "Clipboard unavailable. Select and copy the summary manually.")}</p>}
  </details>;
}
