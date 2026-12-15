import { useEffect, useState } from "react";
import { readPinnedFile, type Receipt } from "./configReceipt";
import { reviewSelection, type ReviewPins } from "./reviewSelection";

type Label = (zh: string, en: string) => string;
type Preview = ReturnType<typeof reviewSelection>;
type Entry = Receipt["missing"][number];

export function roleName(label: Label, item: Pick<Entry, "role" | "slot">) {
  const roles = {
    intent: label("原意图", "Intent"), snapshot: label("原快照", "Original snapshot"),
    record: label("调查记录", "Review record"), handoff: label("交接说明", "Handoff"),
    followUp: label("补件", "Follow-up"),
  };
  return roles[item.role] + (item.slot === undefined ? "" : " #" + item.slot);
}

export function useSelection(files: File[], { record, handoff }: ReviewPins) {
  const [result, setResult] = useState<{ files: File[]; record: string; handoff: string; preview: Preview | null }>();
  useEffect(() => {
    if (!files.length) {
      setResult(undefined);
      return;
    }
    let active = true;
    const publish = (preview: Preview | null) => {
      if (active) setResult({ files, record, handoff, preview });
    };
    Promise.all(files.map(async file => ({ ...await readPinnedFile(file), name: file.name })))
      .then(inputs => reviewSelection(inputs, { record, handoff }))
      .then(publish, () => publish(null));
    return () => { active = false; };
  }, [files, record, handoff]);
  if (result?.files === files && result.record === record && result.handoff === handoff) return result.preview;
}

export function ReviewFiles({ files, preview, label, edit, receipt, groupB, useReport }: {
  files: File[]; preview: Preview | null | undefined; label: Label; edit: (files: File[]) => void;
  receipt?: Receipt; groupB?: boolean; useReport?: (file: File, remaining: File[]) => void;
}) {
  if (!files.length) return null;
  const role = (item: Entry) => roleName(label, item);
  const excluding = preview ? files.length - preview.keep.length : 0;
  const ready = preview?.state === "indexed";
  const remove = (index: number) => files.filter((_, i) => i !== index);
  return <section className="ca-file-selection" aria-label={label("本机文件清单", "Local file list")}>
    {!receipt && <div role="status">
      <strong>{label("本机整理", "Local sorting")}</strong> · {label("仅供选件，仍须重算", "Selection only. Recompute to verify.")}
      {preview === undefined && <p>{label("正在核对文件指纹…", "Reading file digests…")}</p>}
      {(preview === null || preview?.state === "invalid") && <p>{label(
        "无法整理。请核对记录、交接说明和文件内容。", "Cannot sort. Check the record, handoff and file contents.")}</p>}
      {preview?.state === "waiting" && <p>{label(
        "请先补齐记录和交接说明，再按清单找原件。", "Add the record and handoff first to identify the originals.")}</p>}
      {preview?.missing.map(item => <p key={item.role + item.slot}>
        {label("待补 ", "Needed ")}{role(item)} · <code>{item.sha256}</code>
      </p>)}
    </div>}
    {ready && excluding > 0 && <div className="ca-selection-action">
      {useReport && preview.items.some(item => item.report) && <p>{label(
        "如需核对报告，请先在下方把它移到报告栏。", "To check a report, move it to the report field below before filtering.")}</p>}
      <p>{label(`将移出 ${excluding} 份多余或无关文件。磁盘原件不变。`,
        `Exclude ${excluding} duplicate or unrelated files. Files on disk stay unchanged.`)}</p>
      <button type="button" onClick={() => edit(preview.keep.map(index => files[index]))}>
        {label(`只保留所需的 ${preview.keep.length} 份原件`, `Keep only ${preview.keep.length} required files`)}
      </button>
    </div>}
    <ol>{files.map((file, i) => {
      const item = preview?.items[i];
      const problem = receipt?.unexpected.find(entry => entry.position === i + 1);
      const entries = receipt?.matched.filter(entry => entry.position === i + 1) ?? item?.entries;
      return <li key={i}><div>
        <bdi>{file.name}</bdi>
        {item?.collision && <strong>{label("同名但内容不同", "Same name, different contents")}</strong>}
        {item?.duplicate !== undefined && <span>{label("内容同", "Same contents as")} #{item.duplicate + 1}</span>}
        {item?.report ? <>
          <strong>{label("疑似差异报告，须单独核对", "Possible difference report. Check separately.")}</strong>
          {useReport && <button type="button" onClick={() => useReport(file, remove(i))}>
            {label("移到报告栏", "Move to report field")} #{i + 1}
          </button>}
        </> : problem ? <strong>{problem.reason === "EXTRA_COPY"
          ? label("多余副本", "Extra copy") : label("不在清单内或无法读取", "Unlisted or unreadable file")}</strong>
          : entries?.length ? <span>{entries.map(role).join(" · ")}</span>
          : ready && <strong>{label("不在本组清单", "Outside this review")}</strong>}
        {item && <details><summary>SHA-256 · {item.sha256.slice(0, 10)}…</summary><code>{item.sha256}</code></details>}
        <button type="button" onClick={() => edit(remove(i))}>
          {label("移除", "Remove")}{groupB ? " B" : ""} #{i + 1}</button>
      </div></li>;
    })}</ol>
  </section>;
}
