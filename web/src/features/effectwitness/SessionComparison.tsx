import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { compareSessions, locateOriginals, openSessionReview, sessionCheckCommand,
  type LocatedFile, type ReviewRow, type SessionReview } from "./sessionReview";

export function SessionComparison({ before, name, explain }: {
  before: SessionReview; name: string; explain: (key: string) => string;
}) {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [file, setFile] = useState<File>();
  const [pin, setPin] = useState("");
  const [after, setAfter] = useState<SessionReview>();
  const [found, setFound] = useState(new Map<string, LocatedFile>());
  const [error, setError] = useState<"report" | "files">();
  const generation = useRef(0);
  const diff = after && compareSessions(before, after);
  const command = after && file && sessionCheckCommand(before, name, found, locale === "zh-CN",
    { report: after, name: file.name });

  function reset() {
    generation.current++;
    setAfter(undefined);
    setFound(new Map());
    setError(undefined);
  }
  async function compare() {
    if (!file) return;
    reset();
    const id = generation.current;
    try {
      const result = await openSessionReview(file, pin);
      if (id === generation.current) setAfter(result);
    } catch {
      if (id === generation.current) setError("report");
    }
  }
  async function match(files: File[]) {
    if (!diff) return;
    const id = ++generation.current;
    setFound(new Map());
    setError(undefined);
    try {
      const result = await locateOriginals(files, diff.hashes, 64);
      if (id === generation.current) setFound(result);
    } catch {
      if (id === generation.current) setError("files");
    }
  }
  function state(row?: ReviewRow) {
    if (!row) return l("未列入", "Absent");
    if (!row.manual) return l("一致", "Consistent");
    return l("待人工", "Review");
  }
  function evidence(row: ReviewRow, hash: string, title: string) {
    const reading = row.readings.find(r => r.sha256 === hash);
    return <p key={hash}>{title} · {reading
      ? [reading.effect, ...reading.changes, ...reading.gaps].map(explain).join(" · ") : "Witness"}
      {" · "}<code>{hash}</code> {found.has(hash) && <bdi>{found.get(hash)?.name}</bdi>}</p>;
  }
  return <details className="wb-session-diff">
    <summary>{l("对照新版清单，查明待办变化", "Compare an updated review")}</summary>
    <p>{l("上方清单作为旧版。选择新版并填写独立收到的指纹。先预览差异，再用两版原件重算。",
      "The open list is the baseline. Enter the updated list and its trusted digest. Recompute the preview with both sets of originals.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("新版清单 JSON", "Updated review JSON")}<input type="file" accept=".json"
        onChange={e => { reset(); setFile(e.target.files?.[0]); setPin(""); }} /></label>
      <label>{l("新版清单 SHA-256", "Updated SHA-256")}<input type="text" value={pin}
        onChange={e => { reset(); setPin(e.target.value); }} /></label>
      <button type="button" disabled={!file || !pin.trim()} onClick={compare}>{l("对照两版", "Compare lists")}</button>
    </div>
    {error === "report" && <p role="alert" className="wb-alert">{l("新版清单指纹或内容不符。", "Check the updated digest and contents.")}</p>}
    {after && diff && <>
      <p role="status"><strong>{l("对照预览待人工", "Review in preview")} {diff.pending}</strong>
        {" · "}{l("清单待办", "Listed holds")} {before.pending} → {after.pending}
        {" · "}{l("补齐", "Supplied")} {diff.filled} {l("笔", "operations")}</p>
      <p className={diff.removed ? "wb-alert" : undefined}>{l("新增原件", "Added files")} {diff.added}
        {" · "}{l("新版缺少原件", "Omitted files")} {diff.removed}
        {!!diff.removed && l("。先找回缺少的材料，待办减少不能证明问题已解决。", ". Recover missing files before clearing any hold.")}</p>
      <div className="wb-batch-inputs">
        <label>{l("一起选择两版原件，共用文件只需一份", "Select originals from both lists, shared files once")}
          <input type="file" multiple accept=".json" onChange={e => void match(Array.from(e.target.files ?? []))} /></label>
        <span role="status">{l("两版原件匹配", "Combined originals")} {found.size} / {diff.hashes.size}</span>
      </div>
      {error === "files" && <p role="alert" className="wb-alert">{l("请重新选择两版原件，排除清单和无关文件。", "Reselect both sets without lists or unrelated files.")}</p>}
      {found.size < diff.hashes.size && <details className="wb-unmatched">
        <summary>{l("还要找哪些原件", "Originals still needed")} · {diff.hashes.size - found.size}</summary>
        <p>{l("按指纹找回后，把两版原件一起重新选择。", "Locate by digest, then reselect all originals together.")}</p>
        {[...diff.hashes].filter(hash => !found.has(hash)).map(hash => {
          const list = before.hashes.has(hash) ? before : after;
          const side = !before.hashes.has(hash) ? l("仅新版", "Updated only")
            : !after.hashes.has(hash) ? l("仅旧版", "Baseline only") : l("两版共用", "Shared");
          return <p key={hash}>{side} · {list.rows.some(r => r.witness === hash) ? "Witness" : l("调查", "Investigation")}
            {" · "}<code>{hash}</code></p>;
        })}
      </details>}
      {command ? <div className="wb-recompute">
        <p>{l("将两份清单和原件放入同一目录。按上方说明设置 $py，在项目根目录用 PowerShell 7 重算。核对前暂停相关写入。",
          "Keep both lists and originals together. Set $py and run in PowerShell 7 at the project root. Pause disputed writes.")}</p>
        <CopyVerificationCommand key={command} command={command} label={l} copyLabel={l("复制两版重算命令", "Copy comparison command")} />
      </div> : found.size === diff.hashes.size && <p>{l("请使用不同的简单 JSON 文件名。", "Use distinct, simple JSON filenames.")}</p>}
      <ul className="wb-batch-rows">{diff.rows.map(({ key, row, old, updated, conflict, added, removed, manual, filled }) =>
        <li key={key}><details>
          <summary>{manual && <strong>{l("需人工", "Review")} · </strong>}<strong>{conflict ? l("同号执行记录冲突", "Conflicting records")
            : filled ? l("保留原件并补齐缺件", "Missing evidence supplied")
            : !updated ? l("新版未列", "Operation omitted") : !old ? l("新增操作", "New operation")
            : manual && !updated.manual ? l("旧疑点仍需人工核对", "Prior hold still open")
            : manual && !old.manual ? l("新增待办", "New hold")
            : added.length || removed.length ? l("原件变化", "Evidence changed") : l("无变化", "Unchanged")}</strong>
            {" · "}{row.domain === "order" ? l("退款", "Refund") : l("配置", "Configuration")}
            {" · "}{state(old)} → {state(updated)} · <code>{row.operation}</code></summary>
          <p>{l("执行记录", "Session record")} · <code>{row.record}</code></p>
          {old?.blockers.length ? <p>{l("旧版", "Before")} · {old.blockers.map(explain).join(" · ")}</p> : null}
          {updated?.blockers.length ? <p>{l("新版", "After")} · {updated.blockers.map(explain).join(" · ")}</p> : null}
          {old && removed.map(hash => evidence(old, hash, l("新版缺少", "Omitted")))}
          {updated && added.map(hash => evidence(updated, hash, l("新增", "Added")))}
          {!removed.length && !added.length && <p>{l("原件未变", "Same originals")}</p>}
        </details></li>)}</ul>
      <p>{l("以下为旧版清单明细，筛选只作用于旧版。", "The filter below applies only to the baseline list.")}</p>
    </>}
  </details>;
}
