import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { downloadEvidence } from "./evidenceDownload";
import { groupPreview, openSessionScope, previewCoverage, type Scope } from "./sessionScope";
import { compareSessions, holdActions, locateOriginals, openSessionReview, sessionCheckCommand,
  type LocatedFile, type ReviewRow, type SessionReview } from "./sessionReview";

export function SessionComparison({ before, name, explain }: {
  before: SessionReview; name: string; explain: (key: string) => string;
}) {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [file, setFile] = useState<File>();
  const [pin, setPin] = useState("");
  const [after, setAfter] = useState<SessionReview>();
  const [scopeFile, setScopeFile] = useState<File>();
  const [scopePin, setScopePin] = useState("");
  const [scope, setScope] = useState<Scope>();
  const scopeInput = useRef<HTMLInputElement>(null);
  const [found, setFound] = useState(new Map<string, LocatedFile>());
  const [error, setError] = useState<"report" | "files" | "scope">();
  const generation = useRef(0);
  function reset() {
    generation.current++;
    setAfter(undefined);
    setScope(undefined);
    setFound(new Map());
    setError(undefined);
  }
  async function compare() {
    if (!file || !!scopeFile !== !!scopePin.trim()) return;
    reset();
    const id = generation.current;
    let result: SessionReview;
    try {
      result = await openSessionReview(file, pin);
    } catch {
      if (id === generation.current) setError("report");
      return;
    }
    if (id !== generation.current) return;
    try {
      const checked = scopeFile && await openSessionScope(scopeFile, scopePin);
      if (id === generation.current) {
        setScope(checked);
        setAfter(result);
      }
    } catch {
      if (id === generation.current) setError("scope");
    }
  }
  async function match(files: File[]) {
    if (!after) return;
    const id = ++generation.current;
    setFound(new Map());
    setError(undefined);
    try {
      const result = await locateOriginals(files, new Set([...before.hashes, ...after.hashes]), 64);
      if (id === generation.current) setFound(result);
    } catch {
      if (id === generation.current) setError("files");
    }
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
    </div>
    <div className="wb-scope">
      <p>{l("要发现两版都漏掉的会话，请提供从独立账本生成的范围文件。没有范围文件时只能对照已选材料。",
        "To find sessions absent from both lists, include a scope from independent ledgers. Otherwise only selected evidence is compared.")}</p>
      <details>
        <summary>{l("从停写账本生成核查范围", "Create a scope from stopped ledgers")}</summary>
        <p>{l("请先独立确认应查的实例，再为每个实例重复 --owner 参数。交接时单独传递输出的范围指纹。",
          "Independently identify the assigned instances. Repeat --owner for each. Share the resulting scope digest separately.")}</p>
        <code>&amp; $py -E -S -B -X utf8 -m integrations.openjiuwen.session_scope --owner DIRECTORY INSTANCE_ID --save-scope .local/scope.json</code>
      </details>
      <div className="wb-batch-inputs">
        <label>{l("核查范围 JSON（可选）", "Scope JSON (optional)")}<input type="file" accept=".json" ref={scopeInput}
          onChange={e => { reset(); setScopeFile(e.target.files?.[0]); setScopePin(""); }} /></label>
        <label>{l("范围文件 SHA-256", "Scope SHA-256")}<input type="text" value={scopePin}
          onChange={e => { reset(); setScopePin(e.target.value); }} /></label>
        {(scopeFile || scopePin) && <button type="button" onClick={() => {
          reset(); setScopeFile(undefined); setScopePin("");
          if (scopeInput.current) scopeInput.current.value = "";
        }}>{l("移除范围", "Remove scope")}</button>}
      </div>
    </div>
    <div className="wb-batch-inputs">
      <button type="button" disabled={!file || !pin.trim() || !!scopeFile !== !!scopePin.trim()}
        onClick={compare}>{l("对照两版", "Compare lists")}</button>
    </div>
    {error === "report" && <p role="alert" className="wb-alert">{l("新版清单指纹或内容不符。", "Check the updated digest and contents.")}</p>}
    {error === "scope" && <p role="alert" className="wb-alert">{l("范围文件或指纹不符，请核对独立登记。", "Check the scope file and its independent digest.")}</p>}
    {file && after && <ComparisonResult before={before} name={name} after={after} file={file}
      scope={scope} scopeFile={scopeFile} found={found} explain={explain} match={match} fileError={error === "files"} />}
  </details>;
}

export function ComparisonResult({ before, name, after, file, scope, scopeFile, found, explain, match, fileError }: {
  before: SessionReview; name: string; after: SessionReview; file: { name: string };
  scope?: Scope; scopeFile?: { name: string }; found: Map<string, LocatedFile>;
  explain: (key: string) => string; match?: (files: File[]) => void; fileError?: boolean;
}) {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const diff = compareSessions(before, after);
  const coverage = scope && previewCoverage(scope, before, after);
  const group = groupPreview(diff, coverage);
  const [pendingOnly, setPendingOnly] = useState(false);
  const makeCommand = (supplement?: string, trace?: ReviewRow) => sessionCheckCommand(before, name, found, locale === "zh-CN",
    { report: after, name: file.name, scope: scope && scopeFile && { name: scopeFile.name, pin: scope.pin }, supplement, trace });
  const command = makeCommand();

  function state(row?: ReviewRow) {
    if (!row) return l("未列入", "Absent");
    if (!row.manual) return l("一致", "Consistent");
    return l("待人工", "Review");
  }
  function evidence(row: ReviewRow, hash: string, title: string, manual: boolean) {
    const reading = row.readings.find(r => r.sha256 === hash);
    const file = found.get(hash);
    return <div className="wb-reading" key={hash}>
      <strong>{title} · {reading ? l("调查", "Investigation") : "Witness"}</strong>
      {reading && <p>{[reading.effect, ...reading.changes, ...reading.gaps].map(explain).join(" · ")}
        {!!reading.gaps.length && <> · <code>{reading.gaps.join(" · ")}</code></>}</p>}
      <code>{hash}</code>{" "}
      {file && manual ? <button type="button" onClick={() => downloadEvidence(file.bytes, hash + ".json")}>
        {l("下载原件", "Download original")} · <bdi>{file.name}</bdi></button>
        : file ? <bdi>{file.name}</bdi> : <span>{l("尚未匹配", "Not matched")}</span>}
    </div>;
  }
  return <>
      <div className={group === "review" ? "wb-group wb-hold" : "wb-group wb-coverage"}>
        <div role="status">
          <strong>{group === "review" ? l("整组预览仍需人工核对", "Group preview requires review")
            : group === "unknown" ? l("所选操作无待办，范围未知", "No holds in selection. Coverage unknown")
            : l("预览未发现待办，仍需离线重算", "No holds in preview. Recompute offline")}</strong>
          <p>{l("对照预览待人工", "Review in preview")} {diff.pending} {l("笔", "operations")}
            {" · "}{l("清单待办", "Listed holds")} {before.pending} → {after.pending}
            {" · "}{l("补齐", "Supplied")} {diff.filled} {l("笔", "operations")}</p>
          <p>{l("新增原件", "Added files")} {diff.added}{" · "}{l("新版缺少原件", "Omitted files")} {diff.removed}</p>
          {!coverage && <p>{l("调查范围未知。请取得独立登记，核对是否漏查。", "Coverage unknown. Obtain an independent scope to check for omissions.")}</p>}
          {coverage?.conflict && <p>{l("先核对范围外会话或不符的执行记录，禁止合并。", "Resolve out-of-scope sessions or conflicting records before combining evidence.")}</p>}
          {!!coverage?.missingLatest && <p>{l("新版缺调查的登记会话", "Registered sessions without a latest investigation")} {coverage.missingLatest}
            {l("。先找回旧调查，仍缺时请保管人只读补查。", ". Recover prior investigations first, then request read-only checks for remaining gaps.")}</p>}
          {!!diff.removed && <p>{l("新版漏列了旧原件。请保留并核对漏列原因。", "Retain originals omitted from the latest list and check why they were omitted.")}</p>}
          <p>{l("操作数不代表整组完整。核对前暂停相关写入，勿重试。", "Operation counts do not establish completeness. Pause disputed writes. Do not retry.")}</p>
        </div>
        {!!diff.removed && <details className="wb-omitted">
          <summary>{l("查看新版漏列的原件", "Inspect omitted originals")} · {diff.removed}</summary>
          {diff.omitted.map(hash => {
            const row = before.rows.find(r => r.witness === hash || r.readings.some(reading => reading.sha256 === hash))!;
            const source = found.get(hash);
            return <div key={hash} className="wb-reading">
              {row.witness === hash ? "Witness" : l("调查", "Investigation")} · {l("会话", "Session")} <code>{row.session}</code>
              <p>SHA-256 · <code>{hash}</code></p>
              {source ? <button type="button" onClick={() => downloadEvidence(source.bytes, hash + ".json")}>
                {l("下载原件", "Download original")} · <bdi>{source.name}</bdi></button>
                : l("尚未匹配，请按指纹找回原件。", "Not matched. Locate the original by digest.")}
            </div>;
          })}
        </details>}
      </div>
      {coverage && <ScopePreview coverage={coverage} />}
      <div className="wb-batch-inputs">
        {match && <label>{l("一起选择两版原件，共用文件只需一份", "Select originals from both lists, shared files once")}
          <input type="file" multiple accept=".json" onChange={e => void match(Array.from(e.target.files ?? []))} /></label>}
        <span role="status">{l("两版原件匹配", "Combined originals")} {found.size} / {diff.hashes.size}</span>
      </div>
      {fileError && <p role="alert" className="wb-alert">{l("请重新选择两版原件，排除清单和无关文件。", "Reselect both sets without lists or unrelated files.")}</p>}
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
        {scope && <p>{l("请将范围文件也放入同一目录。", "Include the scope file in the same folder.")}</p>}
        <p>{l("将两份清单和原件放入同一目录。按上方说明设置 $py，在项目根目录用 PowerShell 7 重算。核对前暂停相关写入。",
          "Keep both lists and originals together. Set $py and run in PowerShell 7 at the project root. Pause disputed writes.")}</p>
        <CopyVerificationCommand key={command} command={command} label={l} copyLabel={l("复制两版重算命令", "Copy comparison command")} />
        {match && !!coverage?.missingInvestigations.length && <div className="wb-supplement">
          <strong>{l("从停写原目录补查", "Collect missing investigations")}</strong>
          <p>{l("仅在持有原账本的机器上执行。先输入两版材料目录，再输入下列实例的停写原目录。命令会只读查询业务数据，在 .local 下新建目录，保留旧证据并生成更新清单。核查覆盖与业务待办分别看，勿重试写入。",
            "Run on the machine with the original ledger. Enter the evidence folder, then the stopped owner directory. This reads business state and saves retained evidence and an updated list under .local. Check coverage and holds separately. Do not retry writes.")}</p>
          {coverage.missingInvestigations.map(row => {
            const script = makeCommand(row.session);
            return script && <details key={row.session}>
              <summary>{l("补查会话", "Investigate session")} · <code>{row.session}</code></summary>
              <p>{l("原实例", "Expected instance")} · <code>{row.owner}</code></p>
              <CopyVerificationCommand key={script} command={script} label={l} copyLabel={l("复制只读补查命令", "Copy read-only investigation command")} />
            </details>;
          })}
        </div>}
      </div> : found.size === diff.hashes.size && <p>{l("请使用不同的简单 JSON 文件名。", "Use distinct, simple JSON filenames.")}</p>}
      {!!diff.pending && <label><input type="checkbox" checked={pendingOnly} onChange={e => setPendingOnly(e.target.checked)} />
        {l("只看对照后仍需人工的操作", "Show comparison holds only")} · {diff.pending}</label>}
      <ul className="wb-batch-rows">{diff.rows.filter(entry => !pendingOnly || entry.manual).map(entry => {
        const { key, row, old, updated, conflict, added, removed, shared, manual, filled } = entry;
        const trace = manual && command && makeCommand(undefined, row);
        return <li key={key}><details>
          <summary>{manual && <strong>{l("需人工", "Review")} · </strong>}<strong>{conflict ? l("同号执行记录冲突", "Conflicting records")
            : filled ? l("保留原件并补齐缺件", "Missing evidence supplied")
            : !updated ? l("新版未列", "Operation omitted") : !old ? l("新增操作", "New operation")
            : manual && !updated.manual ? l("旧疑点仍需人工核对", "Prior hold still open")
            : manual && !old.manual ? l("新增待办", "New hold")
            : added.length || removed.length ? l("原件变化", "Evidence changed")
            : manual ? l("两版仍待处理", "Hold carried forward") : l("无变化", "Unchanged")}</strong>
            {" · "}{row.domain === "order" ? l("退款", "Refund") : l("配置", "Configuration")}
            {" · "}{state(old)} → {state(updated)} · <code>{row.operation}</code></summary>
          <p>{l("执行记录", "Session record")} · <code>{row.record}</code></p>
          {old?.blockers.length ? <p>{l("旧版", "Before")} · {old.blockers.map(explain).join(" · ")}</p> : null}
          {updated?.blockers.length ? <p>{l("新版", "After")} · {updated.blockers.map(explain).join(" · ")}</p> : null}
          {manual && <div className="wb-hold">
            <strong>{l("先暂停相关写入，勿重试", "Pause disputed writes. Do not retry.")}</strong>
            {holdActions(entry).map(action => <p key={action}>{explain(action)}</p>)}
          </div>}
          {old && removed.map(hash => evidence(old, hash, l("新版缺少", "Omitted"), manual))}
          {manual && old && shared.map(hash => evidence(old, hash, l("两版共用", "Shared"), true))}
          {updated && added.map(hash => evidence(updated, hash, l("新增", "Added"), manual))}
          {!manual && !removed.length && !added.length && <p>{l("原件未变", "Same originals")}</p>}
          {trace && <details className="wb-recompute wb-hold-check">
            <summary>{l("单笔核验，仍重算整组", "Trace this hold across the full selection")}</summary>
            <CopyVerificationCommand key={trace} command={trace} label={l}
              copyLabel={l("复制单笔核验命令", "Copy hold check")} />
          </details>}
        </details></li>;
      })}</ul>
      {match && <p>{l("以下为旧版清单明细，筛选只作用于旧版。", "The filter below applies only to the baseline list.")}</p>}
  </>;
}

function ScopePreview({ coverage }: { coverage: ReturnType<typeof previewCoverage> }) {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const { count, missing, rows, outside, needsReview } = coverage;
  const states = {
    ABSENT: l("未列入", "Absent"), RECORD_DIFFERS: l("执行记录不符", "Record differs"),
    WITNESS_ONLY: l("仅原凭证", "Witness only"), INVESTIGATED: l("有调查", "Investigated"),
  };
  return <div className="wb-coverage">
    <p role="status" className={needsReview ? "wb-alert" : undefined}>
      <strong>{l("新版有调查", "Investigated in latest")} {count}/{rows.length}</strong>
      {" · "}{l("两版均未列入", "Absent from both")} {missing}
      {needsReview && l(" · 请核对范围差异", " · Check scope discrepancies")}
    </p>
    <p>{l("范围按会话计数。请用原件重算，核对实例编号与记录。",
      "Coverage counts sessions. Recompute with originals to check instance IDs and records.")}</p>
    {rows.map(r => <details key={r.session} open={r.after !== "INVESTIGATED" || r.before === "RECORD_DIFFERS"}>
      <summary>{states[r.before]} → {states[r.after]} · <code>{r.session}</code></summary>
      <p>{l("实例", "Instance")} · <code>{r.owner}</code></p>
      <p>{l("预期执行记录", "Expected record")} · <code>{r.record}</code></p>
      {r.before === "INVESTIGATED" && (r.after === "ABSENT" || r.after === "WITNESS_ONLY") &&
        <p>{l("旧版已有调查，先找回并保留旧报告。", "Recover the existing investigation from the earlier list.")}</p>}
    </details>)}
    {outside.map(r => <p key={r.index + r.record}>{l("范围外", "Outside scope")} · {r.index ? l("新版", "After") : l("旧版", "Before")}
      {" · "}<code>{r.session}</code> · <code>{r.record}</code></p>)}
  </div>;
}
