import { useLayoutEffect, useRef, useState } from "react";
import { requestLimit } from "./supplementRequest";
import { readRequestFile } from "./findOriginals";

type Props = {
  label: (zh: string, en: string) => string;
  name: "earlierList" | "requestedList";
  value: string;
  onChange: (text: string) => void;
};

type State = { kind: "reading" | "long" | "invalid" | "unavailable" }
  | { kind: "ready"; side: "A" | "B"; sha256: string };

export function RequestInput({ label, name, value, onChange }: Props) {
  const [state, setState] = useState<State>();
  const picker = useRef<HTMLInputElement>(null);
  const pending = useRef<symbol | null>(null);
  useLayoutEffect(() => () => { pending.current = null; }, []);

  async function load(file: File) {
    const token = pending.current = Symbol();
    onChange("");
    setState({ kind: "reading" });
    const result = await readRequestFile(file);
    if (pending.current !== token) return;
    pending.current = null;
    if (result.kind === "ready") {
      setState({ kind: "ready", side: result.side, sha256: result.sha256 });
      onChange(result.text);
    } else setState(result);
  }

  function edit(text: string) {
    pending.current = null;
    // Native maxLength silently drops a pasted suffix before validation.
    const reject = text.length > requestLimit;
    setState(reject ? { kind: "long" } : undefined);
    onChange(reject ? "" : text);
  }

  const earlier = name === "earlierList";
  const error = state?.kind === "long" ? label(
    "清单超过 2,048 个字符，已整段清空。请只粘贴从 RunProof 到调查标识的完整清单。",
    "List exceeds 2,048 characters. Input cleared. Paste only the full list from RunProof through the review ID.")
    : state?.kind === "invalid" ? label("文件不是完整的补交清单。请重新选择清单文本。",
      "Invalid file. Choose a complete RunProof list.")
    : state?.kind === "unavailable" ? label("读取失败，请重新选择本机清单文件。",
      "Could not read the list. Select the local file again.") : "";

  return <div className="ca-request-input">
    <div>
      <button type="button" onClick={() => picker.current?.click()}>{label("读取清单文件", "Open list file")}</button>
      <input hidden ref={picker} type="file" name={name + "File"} accept=".txt,text/plain" onChange={event => {
        const file = event.target.files?.[0];
        event.target.value = "";
        if (file) void load(file);
      }} />
      <span>{earlier ? label("只在本机核对", "Checked locally")
        : label("更换清单会清空已选文件和指纹", "Changing the list clears files and digests")}</span>
    </div>
    <label>{earlier ? label("或粘贴旧清单", "Or paste an earlier list")
      : label("或粘贴对方的完整清单", "Or paste the entire list you received")}
      <textarea name={name} rows={earlier ? 3 : 4} spellCheck={false} autoComplete="off"
        aria-invalid={!!error} value={value} onChange={event => edit(event.target.value)} />
    </label>
    {state?.kind === "reading" && <p role="status">{label("读取清单中…", "Reading list…")}</p>}
    {state?.kind === "ready" && <p role="status">
      {label(`已读取 ${state.side} 组清单 · 文件 SHA-256`, `Loaded list ${state.side} · File SHA-256`)}
      <code>{state.sha256}</code>
    </p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
