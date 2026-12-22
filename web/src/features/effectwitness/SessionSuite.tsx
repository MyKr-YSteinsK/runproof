import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { previewSuite, statuses, suiteCommand, type Suite } from "./sessionSuiteModel";
import type { Issue } from "./sessionRegressionModel";

export function SessionSuite() {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const [registry, setRegistry] = useState<File>();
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
        <input type="file" onChange={e => { clear(); setRegistry(e.target.files?.[0]); setPin(""); }} /></label>
      <label>{l("独立取得的登记 SHA-256", "Independent registry SHA-256")}
        <input type="text" value={pin} spellCheck={false} onChange={e => { clear(); setPin(e.target.value); }} /></label>
      <label>{l("测试目录", "Run folder")}
        <input type="file" multiple ref={node => node?.setAttribute("webkitdirectory", "")}
          onChange={e => { clear(); setFiles(Array.from(e.target.files ?? [])); }} /></label>
      <label>{l("版本顺序，空格分隔", "Versions in order, space separated")}
        <input type="text" value={order} placeholder="v1 v2" spellCheck={false} maxLength={396}
          onChange={e => { clear(); setOrder(e.target.value); }} /></label>
      <button type="button" disabled={busy || !registry || !pin.trim() || !order.trim() || !files.length} onClick={inspect}>
        {busy ? l("核对中…", "Checking…") : l("核对整个测试集", "Check suite")}</button>
    </div>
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
