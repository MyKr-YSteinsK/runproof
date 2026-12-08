import { useState } from "react";

type Label = (cn: string, en: string) => string;

export function HandoffSummary({ title, text, label }: { title: string; text: string; label: Label }) {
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
    {result?.text === text && <p role="status">{result.status === "copied" ? label("已复制交接摘要。", "Handoff summary copied.")
      : label("无法访问剪贴板。请选中摘要并手动复制。", "Clipboard unavailable. Select and copy the summary manually.")}</p>}
  </details>;
}
