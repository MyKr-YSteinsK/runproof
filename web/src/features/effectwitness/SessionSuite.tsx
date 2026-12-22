import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { RefundReadback } from "./RefundReadback";
import { examCommand, examInputs, feedbackCommand, previewSuite, statuses, suiteCommand, transferCommand, type Exam, type Suite } from "./sessionSuiteModel";
import type { Issue } from "./sessionRegressionModel";

export function SessionSuite() {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const [registry, setRegistry] = useState<File>();
  const [revision, setRevision] = useState(0);
  const [pin, setPin] = useState("");
  const [order, setOrder] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<Suite>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  function clear() {
    generation.current++;
    setError("");
    setResult(undefined);
    setBusy(false);
  }
  async function inspect() {
    if (!registry) return;
    clear();
    const id = generation.current;
    setBusy(true);
    try {
      const preview = await previewSuite(registry, pin, order, files);
      if (generation.current === id) setResult(preview);
    } catch (err) {
      if (generation.current === id) setError(err instanceof Error ? err.message : "REGISTRY");
    } finally {
      if (generation.current === id) setBusy(false);
    }
  }
  const labels = {
    MATCH: l("匹配", "Match"), DIFFERENCES: l("偏差", "Differences"), MISSING_ANSWER: l("缺答卷", "Missing answer"),
    INVALID_ANSWER: l("答卷无效", "Invalid answer"), INVALID_EVIDENCE: l("原件无效", "Invalid evidence"),
  };
  const issues = { MISSED_HOLD: l("漏拦", "Missed hold"), EXTRA_HOLD: l("误拦", "Extra hold"),
    MISSING_REASON: l("缺少理由", "Missing reason"), EXTRA_REASON: l("多报理由", "Extra reason") };
  const render = (issue: Issue) => <li key={[issue.record, issue.operation, issue.code, issue.reason].join(":")}>
    {issues[issue.code]} · {issue.operation === "GROUP" ? l("整组", "Group") : <code>{issue.operation}</code>}
    {issue.reason && <> · <code>{issue.reason}</code></>}
    {issue.record && <p>{l("执行记录", "Record")} <code>{issue.record}</code></p>}
  </li>;
  const command = result && suiteCommand(result, zh);
  return <details className="wb-regression wb-recompute wb-suite">
    <summary>{l("多事故批量复测", "Retest a suite of incidents")}</summary>
    <p>{l("先用 session_suite register 单独登记应测案例。选择登记文件和本次测试目录，按时间填写版本名，漏交的版本也要写。",
      "Register cases with session_suite register. Select the registry and run folder. List versions in order, including missing ones.")}</p>
    <p><code>evidence/checkout/</code> {l("放原件，", "for originals, ")}
      <code>answers/v1/checkout.json</code> {l("放对应版本答卷。", "for its answer.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("测试集登记文件", "Suite registry")}
        <input type="file" onChange={e => { clear(); setRevision(n => n + 1); setRegistry(e.target.files?.[0]); setPin(""); }} /></label>
      <label>{l("独立取得的登记 SHA-256", "Independent registry SHA-256")}
        <input type="text" value={pin} spellCheck={false} onChange={e => { clear(); setRevision(n => n + 1); setPin(e.target.value); }} /></label>
      <label>{l("测试目录", "Run folder")}
        <input type="file" multiple ref={node => node?.setAttribute("webkitdirectory", "")}
          onChange={e => { clear(); setFiles(Array.from(e.target.files ?? [])); }} /></label>
      <label>{l("版本顺序，空格分隔", "Versions in order, space separated")}
        <input type="text" value={order} placeholder="v1 v2" spellCheck={false} maxLength={396}
          onChange={e => { clear(); setOrder(e.target.value); }} /></label>
      <button type="button" disabled={busy || !registry || !pin.trim() || !order.trim() || !files.length} onClick={inspect}>
        {busy ? l("核对中…", "Checking…") : l("核对整个测试集", "Check suite")}</button>
    </div>
    <SessionExam key={revision} registry={registry} pin={pin} />
    {error && <p role="alert" className="wb-alert">{error === "VERSIONS"
      ? l("请填写 1 至 12 个不重复的版本名。", "Enter 1 to 12 distinct version names.")
      : error === "LAYOUT" ? l("请检查目录层级、未登记案例和版本名。", "Check folder layout, unregistered cases and versions.")
      : l("请核对登记文件及独立指纹。", "Check registry and independent digest.")}</p>}
    {result && <>
      <p role="status">{l("应测案例", "Registered cases")} {result.rows.length} · {l("网页预览，须用终端重算。匹配不授权重试。",
        "Preview only. Rebuild offline. A match does not authorize retry.")}</p>
      {result.totals.map((total, index) => <section key={total.name}>
        <h4>{total.name} · {l("匹配", "Matched")} {total.counts[0]}/{result.rows.length}</h4>
        <p>{statuses.slice(1).map((key, i) => labels[key] + " " + total.counts[i + 1]).join(" · ")}</p>
        {index > 0 && <p>{total.compared ? (zh
          ? "可比 " + total.compared + " 组 · 新增 " + total.introduced + " · 修复 " + total.resolved
          : "Comparable " + total.compared + " · Introduced " + total.introduced + " · Resolved " + total.resolved)
          : l("无可比案例", "No comparable cases")}</p>}
        {result.rows.map(row => {
          const cell = row.cells[index];
          return <details key={row.id} className={cell.status === "MATCH" ? "" : "wb-suite-attention"}>
            <summary>{row.id} · {labels[cell.status]}{row.hold && l(" · 整组需人工", " · Group hold")}</summary>
            {!cell.pin && <p>{l("本次没有这份答卷。", "No answer supplied.")}</p>}
            {cell.pin && <p>{l("答卷", "Answer")} <code>{cell.pin}</code></p>}
            {cell.answer && <ul>{cell.answer.issues.map(render)}</ul>}
            {cell.delta && <><p>{l("新增", "Introduced")} {cell.delta.introduced.length} · {l("修复", "Resolved")} {cell.delta.resolved.length}</p>
              {cell.delta.resolved.length > 0 && <><strong>{l("已修复", "Resolved")}</strong><ul>{cell.delta.resolved.map(render)}</ul></>}</>}
            {index > 0 && !cell.delta && <p>{l("与上一版不可比。", "Cannot compare with the previous version.")}</p>}
          </details>;
        })}
      </section>)}
      {command && <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
        copyLabel={l("复制测试集核验命令", "Copy suite check")} />}
    </>}
  </details>;
}

function SessionExam({ registry, pin }: { registry?: File; pin: string }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const [order, setOrder] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<Exam>();
  const [error, setError] = useState("");
  const generation = useRef(0);
  function clear() {
    generation.current++;
    setError("");
    setResult(undefined);
  }
  async function build(grade: boolean) {
    if (!registry) return;
    clear();
    const id = generation.current;
    try {
      const checked = await examInputs(registry, pin, grade ? order : "", grade ? files : []);
      if (id === generation.current) setResult(checked);
    } catch (err) {
      if (id === generation.current) setError(err instanceof Error ? err.message : "REGISTRY");
    }
  }
  const ready = registry && pin.trim();
  const command = result && examCommand(result, zh);
  return <details className="wb-exam">
    <summary>{l("给第三方 Agent 发题与批改", "Prepare and grade an external Agent exam")}</summary>
    <p>{l("只需上方登记文件和独立指纹。发题时在终端指定 evidence 目录。仅交付 questions.json 和空白 reply.json，另传题面指纹。保留原件和批改报告。",
      "Use the registry and independent hash above. Specify evidence in the terminal. Share only questions.json and the blank reply.json, with the question digest separately. Keep originals and grading reports private.")}</p>
    <button type="button" disabled={!ready} onClick={() => build(false)}>{l("生成发题命令", "Prepare exam command")}</button>
    <p>{l("收卷后，每个版本一份完整答卷。按版本命名，如 v1.json、v2.json。终端会按下面的顺序逐份核对。",
      "Collect one complete reply per version. Name them v1.json, v2.json, etc. The terminal checks them in the order below.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("整卷版本顺序", "Reply order")}
        <input type="text" value={order} placeholder="v1 v2" spellCheck={false} maxLength={396}
          onChange={e => { clear(); setOrder(e.target.value); }} /></label>
      <label>{l("选择各版本整卷", "Select complete replies")}
        <input type="file" multiple onChange={e => { clear(); setFiles(Array.from(e.target.files ?? [])); }} /></label>
      <button type="button" disabled={!ready || !files.length || !order.trim()} onClick={() => build(true)}>
        {l("生成批改命令", "Prepare grading command")}</button>
    </div>
    <p>{l("只选首卷可生成错题反馈。按首卷、修订卷的顺序选两版可复测。", "Use one reply for feedback or list the original and revision in order for a retest.")}</p>
    {error && <p role="alert" className="wb-alert">{error === "VERSIONS"
      ? l("请输入 1 至 12 个不同的版本名。", "Enter 1 to 12 distinct versions.")
      : error === "REPLIES" ? l("请核对文件名和数量，每版一份非空 JSON，最多 512 KiB。", "Check filenames and count. One nonempty JSON per version, up to 512 KiB.")
      : l("请核对登记文件和独立指纹。", "Check registry and digest.")}</p>}
    {result && command && <>
      <p role="status">{l("登记组数", "Registered cases")} {result.count} · {l("网页仅固定所选文件，终端核验。匹配不授权重试。",
        "The browser pins files only. Verify in the terminal. A match never authorizes retry.")}</p>
      {result.replies.map(r => <p key={r.version}>{r.version}.json · <code>{r.hash}</code></p>)}
      <SessionFeedback key={command} exam={result} zh={zh} />
      {result.replies.length > 0 && result.replies.length <= 2 &&
        <SessionTransfer key={"transfer-" + command} exam={result} zh={zh} />}
      {result.replies.length > 0 && <RefundReadback key={"audit-" + command} exam={result} zh={zh} />}
      <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
        copyLabel={result.replies.length ? l("复制批改命令", "Copy grading command") : l("复制发题命令", "Copy exam command")} />
    </>}
  </details>;
}

function SessionTransfer({ exam, zh }: { exam: Exam; zh: boolean }) {
  const l = (cn: string, en: string) => zh ? cn : en;
  const [later, setLater] = useState("");
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState("");
  const command = transferCommand(exam, zh, later, answer, feedback);
  return <details className="wb-transfer">
    <summary>{l("换一套题，检查两卷是否共用记录", "Compare another exam and check for reused records")}</summary>
    <p>{l("前卷", "Original")} · {exam.replies.map(r => r.version + ".json").join(" → ")}</p>
    <p>{l("后卷要单独发题和收卷。终端会重新核验两套原件。同一条会话换个名字，或在后卷出现多次，都不会计入无重合案例。",
      "Issue and collect the later exam separately. The terminal rechecks both sets of originals. Renamed or shared sessions do not count as disjoint cases.")}</p>
    <div className="wb-batch-inputs">
      {exam.replies.length === 2 && <label>{l("前卷反馈 SHA-256", "Original feedback SHA-256")}
        <input type="text" value={feedback} spellCheck={false} onChange={e => setFeedback(e.target.value)} /></label>}
      <label>{l("后卷登记 SHA-256", "Later registry SHA-256")}
        <input type="text" value={later} spellCheck={false} onChange={e => setLater(e.target.value)} /></label>
      <label>{l("后卷答卷 SHA-256", "Later reply SHA-256")}
        <input type="text" value={answer} spellCheck={false} onChange={e => setAnswer(e.target.value)} /></label>
    </div>
    {command ? <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={l("复制跨卷核对命令", "Copy exam comparison command")} />
      : <p>{l("每项都要填入独立取得的 64 位十六进制指纹。", "Enter independently obtained 64-digit hexadecimal digests.")}</p>}
  </details>;
}

function SessionFeedback({ exam, zh }: { exam: Exam; zh: boolean }) {
  const [digest, setDigest] = useState("");
  const l = (cn: string, en: string) => zh ? cn : en;
  const [first, revision] = exam.replies;
  if (!first || exam.replies.length > 2) return null;
  const command = feedbackCommand(exam, zh, digest);
  return <details className="wb-feedback">
    <summary>{revision ? l("按原反馈复测修订卷", "Retest against original feedback")
      : l("仅反馈错题位置", "Return incorrect positions only")}</summary>
    <p>{l("首卷", "First")} · <code>{first.version}.json</code>
      {revision && <> → {l("修订卷", "Revision")} · <code>{revision.version}.json</code></>}</p>
    {revision ? <>
      <p>{l("终端会从原件重算反馈，再统计改对、仍错和新增错题。复测报告仅供维护者保存。",
        "Rebuild feedback from originals and count corrected, remaining and new errors. Keep this report private.")}</p>
      <div className="wb-batch-inputs">
        <label>{l("首次发出反馈时保存的 SHA-256", "SHA-256 saved when feedback was issued")}
          <input type="text" value={digest} spellCheck={false} onChange={e => setDigest(e.target.value)} /></label>
      </div>
      {digest && !command && <p role="alert">{l("请输入 64 位十六进制指纹。", "Enter a 64-character hexadecimal digest.")}</p>}
    </> : <p>{l("只交付此命令生成的错题文件，另传反馈指纹。不要发送批改报告。复测时依次填写首卷和修订卷版本，选择两份整卷。",
      "Share only the feedback file from this command and send its digest separately. Keep the grade private. For a retest, select both replies and list the first version before the revision.")}</p>}
    {command && <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={revision ? l("复制反馈复测命令", "Copy retest command") : l("复制错题反馈命令", "Copy feedback command")} />}
  </details>;
}
