import { useEffect, useState } from "react";
import { prepareRequestDownload } from "./findOriginals";
import { RequestInput } from "./RequestInput";
import { readPinnedFile, type Receipt } from "./configReceipt";
import { downloadEvidence } from "./evidenceDownload";
import type { ReviewArchive } from "./reviewArchive";
import { latestAddition, reviewSelection, type ReviewPins } from "./reviewSelection";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { evidenceSha256 } from "./productLocalApi";
import { matchesRequest, roleName, sameMissing, supplementRequest, type Preview } from "./supplementRequest";

type Label = (zh: string, en: string) => string;
type Entry = Receipt["missing"][number];

export function ReviewDownload({ archive, label }: { archive: ReviewArchive; label: Label }) {
  const [failed, setFailed] = useState(false);
  function save() {
    try {
      downloadEvidence(archive.zip, archive.name, archive.zip.type);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }
  return <div className="ca-review-download">
    <button type="button" onClick={save}>{archive.pair
      ? label("下载 A、B 两组原件和报告（ZIP）", "Download A, B and report (ZIP)")
      : label("下载整组原件（ZIP）", "Download verified files (ZIP)")}</button>
    <p>{label(`含本次重算的完整材料，共 ${archive.count} 份。请妥善保管，解压到新建空目录。`,
      `Contains all ${archive.count} files from this check. Keep private and extract into a new empty folder.`)}
      {archive.pair ? label("分别选择 A、B 子目录和外层的 difference.json。",
        " Select the A and B subfolders and difference.json beside them.")
        : label("用下方命令核对解压目录。", " Check the extracted folder with the command below.")}</p>
    {failed && <p role="alert">{label("无法发起下载，请检查浏览器设置。", "Download unavailable. Check browser settings.")}</p>}
  </div>;
}

export function useReviewFiles() {
  const [files, replace] = useState<File[]>([]);
  const [start, setStart] = useState(0);
  function setFiles(next: File[]) {
    setStart(0);
    replace(next);
  }
  function append(selected: File[]) {
    const problem = files.length + selected.length > 16 ? "count"
      : selected.some(file => file.size > 32768) ? "size" : undefined;
    if (problem) {
      setStart(0);
      return problem;
    }
    setStart(files.length);
    replace([...files, ...selected]);
  }
  return { files, start, setFiles, append };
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
      .then(async inputs => ({
        ...reviewSelection(inputs, { record, handoff }),
        scope: await evidenceSha256(new TextEncoder().encode(record + ":" + handoff).buffer),
      }))
      .then(publish, () => publish(null));
    return () => { active = false; };
  }, [files, record, handoff]);
  if (result?.files === files && result.record === record && result.handoff === handoff) return result.preview;
}

function LatestAddition({ preview, start, label }: { preview: Preview; start: number; label: Label }) {
  const batch = latestAddition(preview, start);
  if (!batch) return null;
  const { added, duplicates, reports, lists, other } = batch;
  const waiting = preview.state === "waiting";
  const positions = (list: number[]) => list.map(n => "#" + n).join(", ");
  const count = preview.items.length - start;
  return <div className="ca-latest-addition" role="status">
    <strong>{label(`本次添加 ${count} 份`, `Files just added: ${count}`)} · {waiting
      ? label(`新增基础材料 ${added.length} 份`, `New reference files: ${added.length}`)
      : label(`新补齐 ${added.length} 份`, `New originals: ${added.length}`)}</strong>
    {added.map(({ position, entries }) => <p key={position}>
      {label("文件", "File")} #{position} · {entries.map(entry => roleName(label, entry)).join(" · ")}
    </p>)}
    {!!duplicates.length && <p>{label("重复", "Duplicates")} · {duplicates.map(({ position, first }) =>
      label(`#${position} 同 #${first}`, `#${position} matches #${first}`)).join(" / ")}</p>}
    {!!other.length && <p>{waiting ? label("用途待确认", "Roles pending")
      : label("不在本组清单", "Outside this review")} · {positions(other)}</p>}
    {!!lists.length && <p>{label("另行核对的补交清单", "Missing file lists to check separately")} · {positions(lists)}</p>}
    {!!reports.length && <p>{label("疑似报告，单独核对", "Possible reports to check separately")} · {positions(reports)}</p>}
  </div>;
}

function RequestDownload({ text, label }: { text: string; label: Label }) {
  const [file, setFile] = useState<Awaited<ReturnType<typeof prepareRequestDownload>>>();
  const [status, setStatus] = useState<"started" | "failed">();
  useEffect(() => {
    let active = true;
    prepareRequestDownload(text).catch(() => null).then(ready => {
      if (active) setFile(ready);
    });
    return () => { active = false; };
  }, [text]);
  function download() {
    if (!file) return;
    try {
      downloadEvidence(file.bytes, file.name, "text/plain;charset=utf-8");
      setStatus("started");
    } catch {
      setStatus("failed");
    }
  }
  return <>
    <button type="button" className="ca-list-download" disabled={!file} onClick={download}>
      {label("下载补交清单", "Download missing file list")}
    </button>
    {file && <p className="ca-list-digest">{label("清单文件 SHA-256", "List file SHA-256")}<code>{file.sha256}</code></p>}
    {status === "started" && <p role="status">{label("已请求下载。请检查下载记录，收件后重新核对清单。",
      "Download requested. Check your downloads and recheck the list after receiving files.")}</p>}
    {(status === "failed" || file === null) && <p role="alert">{label("无法下载清单。请复制上方文字。",
      "List download unavailable. Copy the text above.")}</p>}
  </>;
}

function SupplementList({ start, preview, label, side, receipt }: {
  start: number;
  preview: Preview | null | undefined; label: Label; side: "A" | "B"; receipt?: Receipt;
}) {
  const [pasted, setPasted] = useState("");
  if (!preview || (receipt && !sameMissing(preview, receipt.missing))) return null;
  const request = supplementRequest(preview, side, label);
  if (!request) return null;
  return <div className="ca-supplement">
    <LatestAddition preview={preview} start={start} label={label} />
    <div role="status">
      <strong>{side} · {preview.state === "waiting" ? label("记录与交接说明", "Record and handoff")
        : label("已选原件", "Originals selected")} {request.selected} / {request.total}</strong>
      {" · "}{request.count ? label(`待补 ${request.count} 份`, `${request.count} still needed`)
        : preview.items.some(item => item.extra) ? label("请移除多余文件后重算", "Remove extras and recompute")
        : label("已选齐，请从原件重算", "Selection complete. Recompute from files.")}
    </div>
    {request.text && <CopyVerificationCommand key={request.text} label={label} command={request.text}
      copyLabel={label("复制补交清单", "Copy missing file list")}
      copiedLabel={label("已复制清单。补件有变化时请重新复制。", "List copied. Copy again if the missing files change.")}
      unavailableLabel={label("剪贴板不可用。可下载清单或手动复制上方文字。",
        "Clipboard unavailable. Copy the list above manually. You can also download it.")}>
      <RequestDownload text={request.text} label={label} />
    </CopyVerificationCommand>}
    <details>
      <summary>{label("核对旧清单", "Check an earlier list")}</summary>
      <RequestInput label={label} name="earlierList" value={pasted} onChange={setPasted} />
    </details>
    {pasted.trim() && <p role="status">{matchesRequest(pasted, preview, side)
      ? label("与当前缺件一致，原件仍须重算。", "Current list matches. Originals still require verification.")
      : label("旧清单已失效或内容不符，请以当前选择为准。", "List outdated or different. Use the current selection.")}</p>}
  </div>;
}

export function ReviewFiles({ files, start, preview, label, edit, receipt, groupB, verified, useReport }: {
  files: File[]; start: number; preview: Preview | null | undefined; label: Label; edit: (files: File[]) => void;
  receipt?: Receipt; groupB?: boolean; verified?: boolean; useReport?: (file: File, remaining: File[]) => void;
}) {
  if (!files.length) return null;
  const checked = verified || receipt?.review;
  const role = (item: Entry) => roleName(label, item);
  const excluding = preview ? files.length - preview.keep.length : 0;
  const ready = preview?.state === "indexed";
  const listPositions = preview?.items.flatMap((item, i) => item.requestSide ? ["#" + (i + 1)] : []) ?? [];
  const remove = (index: number) => files.filter((_, i) => i !== index);
  return <section className="ca-file-selection" aria-label={label("本机文件清单", "Local file list")}>
    {!receipt && !verified && <div role="status">
      <strong>{label("本机整理", "Local sorting")}</strong> · {label("仅供选件，仍须重算", "Selection only. Recompute to verify.")}
      {preview === undefined && <p>{label("正在核对文件指纹…", "Reading file digests…")}</p>}
      {(preview === null || preview?.state === "invalid") && <p>{label(
        "无法整理。请核对记录、交接说明和文件内容。", "Cannot sort. Check the record, handoff and file contents.")}</p>}
      {preview?.state === "waiting" && <p>{label(
        "请先补齐记录和交接说明，再按清单找原件。", "Add the record and handoff first to identify the originals.")}</p>}
    </div>}
    {preview && listPositions.length > 0 && <div className="ca-selection-action">
      <p role="alert">{label("请把补交清单移出原件", "Remove missing file lists from originals")} · {listPositions.join(", ")}</p>
      <p>{label("保留其他选择和磁盘文件。要比对清单，请先选原件，再展开「核对旧清单」。",
        "Other selections and files on disk stay unchanged. Select originals first, then use Check an earlier list.")}</p>
      <button type="button" onClick={() => edit(files.filter((_, i) => !preview.items[i].requestSide))}>
        {label("仅移出补交清单", "Remove lists only")} ({listPositions.length})
      </button>
    </div>}
    {!checked && <SupplementList start={start} preview={preview} receipt={receipt}
      label={label} side={groupB ? "B" : "A"} />}
    {ready && excluding > listPositions.length && <div className="ca-selection-action">
      {useReport && preview.items.some(item => item.report) && <p>{label(
        "如需核对报告，请先在下方把它移到报告栏。", "To check a report, move it to the report field below before filtering.")}</p>}
      <p>{preview.items.some(item => item.extra)
        ? label(`将移出 ${excluding} 份副本或无关文件。磁盘原件不变。`,
          `Exclude ${excluding} duplicate or unrelated files. Files on disk stay unchanged.`)
        : label("同一内容被多次引用。这些副本可以保留，也可以先去重。核验通过后压缩包内只存一份。",
          "Multiple references use the same contents. Removing duplicates is optional. The verified ZIP stores one copy.")}</p>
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
        {item?.requestSide ? <strong>{label("补交清单", "Missing file list")} · {item.requestSide}</strong>
          : item?.report ? <>
          <strong>{label("疑似差异报告，须单独核对", "Possible difference report. Check separately.")}</strong>
          {useReport && <button type="button" onClick={() => useReport(file, remove(i))}>
            {label("移到报告栏", "Move to report field")} #{i + 1}
          </button>}
        </> : item?.wrongAnchor ? <strong>{roleName(label, { role: item.wrongAnchor })} · {label(
          "文件格式与指纹栏不符，请重新核对指纹", "File format does not match this field. Recheck the digest.")}</strong>
          : problem ? <strong>{problem.reason === "EXTRA_COPY"
          ? label("多余副本", "Extra copy") : label("不在清单内或无法读取", "Unlisted or unreadable file")}</strong>
          : item?.extra && item.entries.length ? <strong>{label("多余副本", "Extra copy")}</strong>
          : entries?.length ? <span>{entries.map(role).join(" · ")}</span>
          : ready && <strong>{label("不在本组清单", "Outside this review")}</strong>}
        {item && <details><summary>SHA-256 · {item.sha256.slice(0, 10)}…</summary><code>{item.sha256}</code></details>}
        <button type="button" onClick={() => edit(remove(i))}>
          {label("移除", "Remove")}{groupB ? " B" : ""} #{i + 1}</button>
      </div></li>;
    })}</ol>
  </section>;
}
