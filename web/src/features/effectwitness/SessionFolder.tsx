import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { ComparisonResult } from "./SessionComparison";
import { receiveSessionFolder } from "./sessionFolderModel";

export function SessionFolder({ explain }: { explain: (key: string) => string }) {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [folder, setFolder] = useState(true);
  const [files, setFiles] = useState<File[]>([]);
  const [text, setText] = useState("");
  const [result, setResult] = useState<Awaited<ReturnType<typeof receiveSessionFolder>>>();
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  function clear() {
    generation.current++;
    setBusy(false);
    setResult(undefined);
  }
  async function inspect() {
    clear();
    const id = generation.current;
    setBusy(true);
    const next = await receiveSessionFolder(files, text);
    if (id === generation.current) {
      setBusy(false);
      setResult(next);
    }
  }
  const reasons = {
    pins: l("请粘贴完整的三项独立指纹，三项应各不相同。", "Paste three distinct digests in the indicated format."),
    count: l("请一次选择 1 至 35 份文件。", "Select 1 to 35 files at once."),
    path: l("请只选同一层文件，避免选入子目录。", "Choose one flat folder without nested files."),
    name: l("请使用互不重名的简单 .json 文件名。", "Use distinct, simple .json names."),
    size: l("空文件或大小超限", "Empty or oversized file"),
    read: l("读取失败，请重新选择", "Could not read file. Reselect it."),
    duplicate: l("两份文件内容相同，请只保留一份副本供复核", "Duplicate contents. Select one copy."),
    invalid: l("内容格式不符", "Invalid contents"),
    missing: l("未找到匹配指纹的文件", "Missing digest match"),
    extra: l("文件不在这次交接中", "Unlisted file"),
    unknown: l("清单不全，暂时无法归类", "Cannot identify without both lists"),
  };
  const roles = { before: l("旧版清单", "Baseline"), review: l("新版清单", "Updated review"),
    scope: l("范围", "Scope"), investigation: l("调查", "Investigation"), witness: "Witness" };
  return <div className="wb-session-diff wb-session-folder">
    <p>{l("只选择补查输出目录。请从独立可信渠道取得发送人在终端看到的指纹行，勿用收到的文件自行生成。",
      "Choose only the supplement output. Obtain the sender’s digest line independently. Do not derive it from the folder.")}</p>
    <div className="wb-batch-inputs">
      <label>{folder ? l("补查目录", "Supplement folder") : l("同一目录下的全部文件", "All files from one folder")}
        <input key={String(folder)} type="file" multiple ref={element => {
          if (folder && element && !element.hasAttribute("webkitdirectory")) element.setAttribute("webkitdirectory", "");
        }} onChange={e => { clear(); setFiles(Array.from(e.target.files ?? [])); }} /></label>
      <button type="button" onClick={() => { clear(); setFiles([]); setFolder(!folder); }}>
        {folder ? l("改用多选文件", "Select files instead") : l("改选目录", "Select folder instead")}</button>
    </div>
    <label>{l("单独收到的指纹行", "Independent digest line")}
      <textarea value={text} rows={3} spellCheck={false} maxLength={512} placeholder="before=… review=… scope=…"
        onChange={e => { clear(); setText(e.target.value); }} /></label>
    <div className="wb-batch-inputs">
      <button type="button" disabled={busy || !files.length || !text.trim()} onClick={inspect}>
        {l("核对补查目录", "Check supplement folder")}</button>
      <span role="status">{busy ? l("正在核对…", "Checking…") : l("已选文件", "Selected files") + " " + files.length}</span>
    </div>
    {result && !result.ok && <div role="alert" className="wb-alert">
      <strong>{l("请保留原件，核对指纹和文件后再选择。", "Preserve the originals. Check the digests and reselect.")}</strong>
      {result.problems.map(({ reason, role, name, hash }, index) => <p key={index}>
        {reasons[reason]} {role && roles[role]} {name && <bdi>{name}</bdi>} {hash && <code>{hash}</code>}
      </p>)}
    </div>}
    {result?.ok && <>
      <strong role="status">{l("文件指纹已匹配，仍需离线重算。", "File digests matched. Offline recomputation required.")}</strong>
      <p>{roles.before} · <bdi>{result.before.name}</bdi> → {roles.review} · <bdi>{result.after.name}</bdi>
        {" · "}{roles.scope} · <bdi>{result.scope.name}</bdi></p>
      <ComparisonResult before={result.before.value} name={result.before.name} after={result.after.value}
        file={result.after} scope={result.scope.value} scopeFile={result.scope} found={result.found} explain={explain} />
    </>}
  </div>;
}
