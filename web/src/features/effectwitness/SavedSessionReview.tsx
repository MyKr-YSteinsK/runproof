import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { downloadEvidence } from "./evidenceDownload";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { SessionComparison } from "./SessionComparison";
import { SessionFolder } from "./SessionFolder";
import { SessionSuite } from "./SessionSuite";
import { locateOriginals, openSessionReview, sessionCheckCommand, type LocatedFile, type SessionReview } from "./sessionReview";

const explanations = new Map<string, [string, string]>([
  ["MISSING_INVESTIGATION", ["只有执行凭证，需补调查报告", "Only a Witness is available. Obtain the investigation."]],
  ["MISSING_WITNESS", ["需补交同一次执行的原凭证", "Obtain the original Witness for this execution."]],
  ["SESSION_NOT_COMPLETED", ["会话未完成，请保留已有记录", "Incomplete session. Keep the retained records."]],
  ["SESSION_RECORDS_DIFFER", ["会话编号相同，执行记录不同，请分开核对", "Different records for this session. Review separately."]],
  ["COMMITTED", ["本次读回确认效果", "Effect observed in this readback"]],
  ["STATE_RECEIPT_MISMATCH", ["状态与收据不一致", "State and receipts disagree"]],
  ["UNCONFIRMED", ["无法确认效果", "Effect unconfirmed"]],
  ["NO_EFFECT_OBSERVED", ["未观察到效果", "No effect observed"]],
  ["STATE", ["状态与执行时不同", "State changed since execution"]],
  ["RECEIPTS", ["收据与执行时不同", "Receipts changed since execution"]],
  ["TARGET_UNREADABLE", ["业务数据无法读取", "Business data could not be read"]],
  ["TARGET_ABSENT", ["未找到原业务目标", "Original target not found"]],
  ["SQLITE_WAL_UNSUPPORTED", ["当前数据库日志模式不支持只读核对", "Database log mode unsupported for readback"]],
  ["AUTHORITY_IDENTITY_MISMATCH", ["业务实例身份不符", "Business instance mismatch"]],
  ["AUTHORITY_OPERATION", ["业务操作不符", "Business operation mismatch"]],
  ["AUTHORITY_STATE", ["业务状态不符合约定", "Unexpected business state"]],
  ["CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND", ["读回与执行时不同", "Readback differs from execution"]],
  ["EFFECT_EVIDENCE_INCOMPLETE", ["效果证据不全", "Incomplete effect evidence"]],
  ["NO_PERSISTED_BEFORE", ["缺少执行前的状态", "Missing pre-execution state"]],
  ["COMMITTED_WITHOUT_RECORDED_WRITE_INTENT", ["缺少对应的写入意图记录", "Missing recorded write intent"]],
  ["FAULT_EVENT_NOT_PERSISTED", ["缺少故障事件记录", "Missing fault event record"]],
  ["SEPARATE_RECORDS", ["按执行记录指纹分开核对原账本，禁止合并", "Check the original ledger by record digest. Keep conflicting records separate."]],
  ["RESTORE_OMITTED", ["找回新版漏掉的原件，保留旧版疑点", "Recover omitted originals. Keep prior holds open."]],
  ["CHECK_TARGET", ["请保管人核对原实例和目标可读性，再单独保存只读调查", "Check the original instance and target availability, then retain a separate read-only investigation."]],
  ["RECONCILE_READINGS", ["核对执行时的状态、收据与各次读回。正常读回不能清除旧疑点", "Compare state and receipts with each readback. A clean reading cannot clear a prior concern."]],
]);

export function SavedSessionReview() {
  const { locale } = useI18n();
  const l = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const explain = (key: string) => {
    const pair = explanations.get(key);
    return pair ? l(...pair) : key;
  };
  const [folder, setFolder] = useState(false);
  const [file, setFile] = useState<File>();
  const [pin, setPin] = useState("");
  const [report, setReport] = useState<SessionReview>();
  const [located, setLocated] = useState(new Map<string, LocatedFile>());
  const [error, setError] = useState<"report" | "files">();
  const [onlyManual, setOnlyManual] = useState(false);
  const generation = useRef(0);
  function reset() {
    generation.current++;
    setError(undefined);
    setReport(undefined);
    setLocated(new Map());
    setOnlyManual(false);
  }
  async function open() {
    if (!file) return;
    reset();
    const id = generation.current;
    try {
      const result = await openSessionReview(file, pin);
      if (generation.current === id) setReport(result);
    } catch {
      if (generation.current === id) setError("report");
    }
  }
  async function locate(files: File[]) {
    if (!report) return;
    const id = ++generation.current;
    setLocated(new Map());
    setError(undefined);
    try {
      const result = await locateOriginals(files, report.hashes);
      if (generation.current === id) setLocated(result);
    } catch {
      if (generation.current === id) setError("files");
    }
  }
  function source(hash: string, title: string) {
    const match = located.get(hash);
    return <p>{title} · <code>{hash}</code> {match && <button type="button"
      onClick={() => downloadEvidence(match.bytes, hash + ".json")}>
      {l("下载原件", "Download original")} · <bdi>{match.name}</bdi></button>}</p>;
  }
  const command = report && file && sessionCheckCommand(report, file.name, located, locale === "zh-CN");
  return <section className="wb-panel wb-sessions" id="wb-sessions" aria-labelledby="session-review-title">
    <h2 id="session-review-title">{l("多会话调查交接", "Session review handoff")}</h2>
    <div className="wb-batch-inputs">
      <button type="button" onClick={() => { reset(); setFile(undefined); setPin(""); setFolder(!folder); }}>
        {folder ? l("返回分步核对", "Back to individual files") : l("一次接收补查目录", "Receive a supplement folder")}</button>
    </div>
    {folder ? <SessionFolder explain={explain} /> : <>
    <p>{l("选择离线核验生成的清单，填写从可信渠道收到的清单指纹。文件只在本机读取。",
      "Select the offline review and enter its independently trusted digest. Files stay on this device.")}</p>
    <details><summary>{l("如何生成或重算清单", "Create or recompute a review")}</summary>
      <p>{l("在项目根目录运行。按需重复文件参数，每份文件都要提供独立保存的 SHA-256。输出路径须为 .local 下的新文件。",
        "Run from the repository root. Repeat file arguments with trusted hashes. Save to a new file under .local.")}</p>
      <code>&amp; $py -E -S -B -X utf8 -m integrations.openjiuwen.review_sessions --investigation REPORT SHA256 --witness WITNESS SHA256 --save-report .local/review.json</code>
      <p>{l("独立重算时保留原件参数，把保存选项替换为", "To recompute, keep the source arguments and replace the save option with")} <code>--check-report .local/review.json SHA256</code></p>
    </details>
    <div className="wb-batch-inputs">
      <label>{l("会话清单 JSON", "Session review JSON")}<input type="file" accept=".json" onChange={e => {
        reset(); setFile(e.target.files?.[0]); setPin("");
      }} /></label>
      <label>{l("清单 SHA-256", "Review SHA-256")}<input type="text" value={pin}
        onChange={e => { reset(); setPin(e.target.value); }} /></label>
      <button type="button" disabled={!file || !pin.trim()} onClick={open}>{l("查看操作清单", "Open operation list")}</button>
    </div>
    {error === "report" && <p className="wb-alert" role="alert">{l("清单指纹、内容或格式不符，请检查原文件。", "Check the report fingerprint, contents and format.")}</p>}
    {report && <div className="wb-batch-result">
      <strong role="status">{l("需人工核对", "Manual review")} {report.pending} / {report.rows.length}</strong>
      <span> · {l("会话", "Sessions")} {new Set(report.rows.map(row => row.session)).size}
        {" · "}{l("不同文件", "Distinct files")} {report.hashes.size}</span>
      <p>{l("此处只核对清单和文件指纹。请用原件离线重算，核对前暂停相关写入，勿重试。",
        "This view checks file fingerprints only. Recompute offline with originals. Pause disputed writes and do not retry.")}</p>
      <div className="wb-batch-inputs">
        <label>{l("选择调查与原凭证定位原件", "Locate investigations and Witnesses")}<input type="file" multiple accept=".json"
          onChange={e => void locate(Array.from(e.target.files ?? []))} /></label>
        <span role="status">{l("匹配原件", "Matched originals")} {located.size} / {report.hashes.size}</span>
      </div>
      {error === "files" && <p role="alert">{l("文件不属于此清单、无法读取或超限。请重新选择整组原件。",
        "Unlisted, unreadable or oversized input. Select the originals again.")}</p>}
      {command ? <details className="wb-recompute">
        <summary>{l("用原件重算清单", "Recompute from originals")}</summary>
        <p>{l("把清单和原件放在同一目录。在项目根目录打开 PowerShell 7，将 $py 设为已安装的 Python 路径。运行命令后输入材料目录。",
          "Keep the report and originals in one folder. In PowerShell 7 at the project root set $py to the installed Python path. Run the command and enter that folder.")}</p>
        <CopyVerificationCommand key={command} command={command} label={l} copyLabel={l("复制重算命令", "Copy recomputation command")} />
      </details> : located.size === report.hashes.size && <p>{l("请为文件使用互不重复的简单 JSON 文件名，再重新选择。",
        "Use distinct, simple JSON filenames and select the files again.")}</p>}
      {file && <SessionComparison key={report.pin} before={report} name={file.name} explain={explain} />}
      <label><input type="checkbox" checked={onlyManual} onChange={e => setOnlyManual(e.target.checked)} />
        {l("只看待人工操作", "Only operations needing review")}</label>
      <ul className="wb-batch-rows">{report.rows.filter(row => row.manual || !onlyManual).map(row =>
        <li key={row.record + row.domain}>
          <details>
            <summary><strong>{row.manual ? l("需人工", "Review") : l("所选记录一致", "Consistent in selection")}</strong>
              {" · "}{row.domain === "order" ? l("退款", "Refund") : l("配置", "Configuration")} · <code>{row.operation}</code>
              {Array.from(new Set([...row.blockers, ...row.readings.flatMap(r => r.effect === "COMMITTED" ? [] : [r.effect])]))
                .map(code => <span key={code}> · {explain(code)}</span>)}</summary>
            <p>{l("执行记录指纹", "Session record digest")} · <code>{row.record}</code></p>
            {row.witness && source(row.witness, "Witness")}
            {row.readings.map(r => <div key={r.sha256} className="wb-reading">
              {source(r.sha256, l("调查", "Investigation"))}
              <p>{[r.effect, ...r.changes].map(explain).join(" · ")}</p>
              {!!r.gaps.length && <code>{r.gaps.join(" · ")}</code>}
            </div>)}
          </details>
        </li>)}</ul>
    </div>}
    </>}
    <SessionSuite key={String(folder)} />
  </section>;
}
