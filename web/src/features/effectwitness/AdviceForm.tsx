import { useState, type FormEvent, type ReactNode } from "react";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";

export function AdviceForm<T>({ l, read, children, allowSingle = false }: {
  l: Label; read: (files: PinnedFile[]) => Promise<T>; allowSingle?: boolean;
  children: (result: T, labels: string[]) => ReactNode;
}) {
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }, { pin: "" }]);
  const { outcome, reset, check } = useFileCheck<T>();
  const [slot, code] = outcome.status === "error" ? outcome.code.split("/") : [];
  const busy = outcome.status === "busy";
  const enabled = !busy && files.every(f => f.file && f.pin.trim());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (enabled) void check(() => read(files));
  };
  const label = (i: number) => l("答卷 ", "Reply ") + (i + 1);
  return <>
    <form onSubmit={submit}>
      <h3>{l("核对收到的答卷", "Check received replies")}</h3>
      <div className="dq-filter" role="group" aria-label={l("答卷数量", "Reply count")}>
        {(allowSingle ? [1, 2, 3] : [2, 3]).map(n => <button type="button" key={n} id={"rf-count-" + n} aria-pressed={files.length === n} onClick={() => {
          if (n === files.length) return;
          reset(); setFiles(Array.from({ length: n }, (_, i) => files[i] ?? { pin: "" }));
        }}>{l(["单份核对", "两份对照", "三份横向对照"][n - 1], ["One reply", "Compare two", "Compare three"][n - 1])}</button>)}
      </div>
      <div className="dq-inputs">
        {files.map((entry, i) => <DecisionInput key={i} l={l} name={"rf-reply-" + (i + 1)}
          title={label(i)} value={entry} change={next => {
            reset(); setFiles(current => current.map((item, j) => i === j ? next : item));
          }} />)}
      </div>
      <button className="dq-next" id="rf-compare" type="submit" disabled={!enabled}>
        {busy ? l("正在核对…", "Checking…") : l("逐笔核对", "Check replies")}</button>
      {outcome.status === "error" && <p role="alert">{l("答卷 ", "Reply ")}{slot} · {errorMessage(code, l)}</p>}
    </form>
    {outcome.status === "ready" && children(outcome.data, files.map((_, i) => label(i)))}
  </>;
}
