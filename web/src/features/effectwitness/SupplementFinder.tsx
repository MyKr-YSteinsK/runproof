import { useState } from "react";
import { configSaveFingerprint as fingerprint } from "./configSaveHandoff";
import { checkRequest, findOriginals, parseRequest, requestLimit } from "./findOriginals";
import { useSelection } from "./ReviewFiles";
import { missingFiles, roleName } from "./supplementRequest";

type Label = (zh: string, en: string) => string;
const emptyPins = { record: "", handoff: "" };

export function SupplementFinder({ label }: { label: Label }) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [pins, setPins] = useState<typeof emptyPins | null>(null);
  const [error, setError] = useState<"size" | "count">();
  const request = parseRequest(text);
  const valid = pins && fingerprint.test(pins.record) && fingerprint.test(pins.handoff) && pins.record !== pins.handoff;
  const preview = useSelection(files, valid ? pins : emptyPins);
  const check = request && pins && valid && preview ? checkRequest(request, preview) : null;
  const matches = request && preview && !error && (!pins || check === "consistent")
    ? findOriginals(request, preview.items) : null;
  function select(next: File[]) {
    if (next.length > 16) return setError("count");
    if (next.some(file => file.size > 32768)) return setError("size");
    setError(undefined);
    setFiles(next);
  }
  function candidate(i: number) {
    const item = preview?.items[i];
    return <li key={i}><div>
      <span>#{i + 1} · <bdi>{files[i].name}</bdi></span>
      {item?.report && <strong>{label("疑似差异报告，已排除", "Possible difference report excluded")}</strong>}
      {item?.collision && <strong>{label("同名但内容不同", "Same name, different contents")}</strong>}
      {item?.duplicate !== undefined && <span>{label("内容同", "Same contents as")} #{item.duplicate + 1}</span>}
      <button type="button" onClick={() => select(files.filter((_, j) => j !== i))}>
        {label("移除候选", "Remove candidate")} #{i + 1}</button>
    </div></li>;
  }

  return <section className="ca-config-save-form ca-receiver ca-finder">
    <p>{label("帮同事从本机文件中找出缺件。这里只比对文件内容，不上传或发送。转交前请向对方确认身份、用途和最新需求。",
      "Find files for a colleague locally. Nothing is uploaded or sent. Confirm the recipient, purpose and current needs before sharing.")}</p>
    <label>{label("粘贴对方的完整补交清单，修改会清空选择", "Paste the full missing file list. Editing clears the selection.")}
      <textarea name="requestedList" autoComplete="off" spellCheck={false} rows={4} value={text}
        maxLength={requestLimit + 1} onChange={event => {
          setText(event.target.value);
          select([]);
          // Clear the digests without silently switching off independent checks.
          setPins(pins ? emptyPins : null);
        }} />
    </label>
    {text.trim() && !request && <p role="alert">{label(
      "清单格式不符。请重新复制完整的 RunProof 清单，包含组别、每行指纹和末尾的调查标识。",
      "Invalid list. Copy the entire RunProof list including the set, each digest and the final review ID.")}</p>}
    {request && <>
      <div className="ca-report-choice">
        <label><input type="checkbox" name="checkRequest" checked={!!pins}
          onChange={e => setPins(e.target.checked ? emptyPins : null)} />
          {label("另用可信指纹核对用途", "Check roles with independent digests")}</label>
        {pins ? <>
          <p>{label("另行取得两串指纹。核对原意图或快照时，请把调查记录和交接说明也选入下方。",
            "Obtain both digests separately. For intent or snapshot requests, also select the record and handoff below.")}</p>
          <div className="ca-prepared-fields">
            {(["record", "handoff"] as const).map(key => <label key={key}>{roleName(label, { role: key })} SHA-256
              <input type="text" name={"finder-" + key} spellCheck={false} autoComplete="off" value={pins[key]}
                onChange={event => setPins({ ...pins, [key]: event.target.value.trim().toLowerCase() })} />
            </label>)}
          </div>
          {!valid && <p>{label("请填两份不同的完整 SHA-256。", "Enter two distinct SHA-256 digests.")}</p>}
        </> : <p>{label("仅按清单找候选。清单可能被改动，尚未核对调查和用途。",
          "Candidates only. The list may have been edited. Review and roles unchecked.")}</p>}
      </div>
      <label>{label("添加候选文件，可分次选择，最多 16 份，每份 32 KiB", "Add candidates in stages, up to 16 files of 32 KiB each")}
        <input type="file" name="finderFiles" multiple onChange={event => {
          const next = Array.from(event.target.files ?? []);
          event.target.value = "";
          if (next.length) select([...files, ...next]);
        }} />
      </label>
      {error ? <div role="alert">
        {error === "size" ? label("有文件超过 32 KiB，本批未加入。", "A file exceeds 32 KiB. Batch not added.")
          : label("总数超过 16 份，本批未加入。", "More than 16 files. Batch not added.")}
        {!!files.length && <button type="button" onClick={() => select(files)}>
          {label("查看原选择", "Show previous selection")}</button>}
      </div> : files.length > 0 && <>
        {preview === undefined && <p role="status">{label("正在核对文件指纹…", "Reading file digests…")}</p>}
        {preview === null && <p role="alert">{label("读取失败，请清空后重新选择。", "Read failed. Clear the selection and try again.")}</p>}
        {check === "anchors" && <p role="status">{label("请补选对应的调查记录和交接说明。", "Add the matching record and handoff.")}</p>}
        {check === "conflict" && <p role="alert">{label("清单、可信指纹或原件不符，请向对方核对后再找。", "List, digests or originals disagree. Check with the requester.")}</p>}
      </>}
      {matches && <div className="ca-finder-results">
        <div role="status">
          <strong>{request.side} · {label("找到", "Found")} {matches.found} / {matches.positions.size}</strong>
          {" · "}{label("同一指纹只需一份", "One copy per digest")}
          {check === "consistent" && <p>{label("所列用途与可信材料一致，仍须确认最新需求。",
            "Listed roles match the reference material. Confirm the latest request.")}</p>}
        </div>
        {missingFiles(request.missing, label).map(({ roles, sha256 }) => {
          const positions = matches.positions.get(sha256)!;
          return <article key={sha256} className={"ca-file-selection" + (positions.length ? "" : " ca-not-found")}>
            <h4>{roles} · {positions.length ? label(`候选 ${positions.length} 份`, positions.length === 1 ? "1 candidate" : `${positions.length} candidates`)
              : label("未找到", "Not found")}</h4>
            <code>{sha256}</code>
            {positions.length > 0 && <ul>{positions.map(candidate)}</ul>}
          </article>;
        })}
        {matches.others.length > 0 && <details className="ca-file-selection">
          <summary>{label("其他文件，未计入", "Other files excluded")} · {matches.others.length}</summary>
          <ul>{matches.others.map(candidate)}</ul>
        </details>}
      </div>}
      {files.length > 0 && <div className="ca-actions"><button type="button" onClick={() => select([])}>
        {label("清空候选文件", "Clear candidates")} ({files.length})</button></div>}
    </>}
  </section>;
}
