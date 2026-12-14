import { useState, type FormEvent, type ReactNode } from "react";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";

export function AdviceForm<T>({ l, read, children, allowSingle = false, versionLabels }: {
  l: Label; read: (files: PinnedFile[], versions: boolean) => Promise<T>; allowSingle?: boolean;
  versionLabels?: string[];
  children: (result: T, labels: string[], versions: boolean) => ReactNode;
}) {
  const [files, setFiles] = useState<PinnedFile[]>([{ pin: "" }, { pin: "" }]);
  const { outcome, reset, check } = useFileCheck<T>();
  const [slot, code] = outcome.status === "error" ? outcome.code.split("/") : [];
  const busy = outcome.status === "busy";
  const enabled = !busy && files.every(f => f.file && f.pin.trim());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (enabled) void check(() => read(files, versions));
  };
  const [versions, setVersions] = useState(false);
  const label = (i: number) => versions && versionLabels ? versionLabels[i] : l("答卷 ", "Reply ") + (i + 1);
  const switchMode = (ordered: boolean) => {
    if (ordered === versions) return;
    reset();
    setVersions(ordered);
    if (ordered && files.length === 1) setFiles([...files, { pin: "" }]);
  };
  return <>
    <form onSubmit={submit}>
      <h3>{l("核对收到的答卷", "Check received replies")}</h3>
      {versionLabels && <div className="dq-filter" role="group" aria-label={l("比较方式", "Comparison mode")}>
        <button type="button" id="rf-peers" aria-pressed={!versions} onClick={() => switchMode(false)}>
          {l("横向核对", "Peer review")}</button>
        <button type="button" id="rf-versions" aria-pressed={versions} onClick={() => switchMode(true)}>
          {l("查改版风险", "Check regressions")}</button>
      </div>}
      {versions && <p>{l("请按旧版、新版、复测的顺序选文件。切换比较方式会保留已选文件，请确认顺序。",
        "Select files in baseline, candidate and optional retest order. Switching modes keeps selected files. Confirm their roles.")}</p>}
      <div className="dq-filter" role="group" aria-label={l("答卷数量", "Reply count")}>
        {(allowSingle && !versions ? [1, 2, 3] : [2, 3]).map(n => <button type="button" key={n} id={"rf-count-" + n} aria-pressed={files.length === n} onClick={() => {
          if (n === files.length) return;
          reset(); setFiles(Array.from({ length: n }, (_, i) => files[i] ?? { pin: "" }));
        }}>{versions ? (n === 2 ? l("旧版与新版", "Baseline and candidate") : l("加上复测", "Include retest")) :
          l(["单份核对", "两份对照", "三份横向对照"][n - 1], ["One reply", "Compare two", "Compare three"][n - 1])}</button>)}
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
    {outcome.status === "ready" && children(outcome.data, files.map((_, i) => label(i)), versions)}
  </>;
}
