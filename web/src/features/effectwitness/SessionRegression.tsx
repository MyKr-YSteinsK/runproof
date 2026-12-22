import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { downloadEvidence } from "./evidenceDownload";
import { actionReasons, blankSheet, changes, groupReasons, maxAnswers, previewAnswer, regressionCommand,
  sessionDecisions, type Answer, type Issue } from "./sessionRegressionModel";
import type { SessionReview } from "./sessionReview";
import type { Scope } from "./sessionScope";

export function SessionRegression({ before, after, scope, explain }: {
  before: SessionReview; after: SessionReview; scope: Scope; explain: (key: string) => string;
}) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const sheet = sessionDecisions(before, after, scope);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const labels = {
    MISSED_HOLD: l("漏拦", "Missed hold"), EXTRA_HOLD: l("误拦", "Extra hold"),
    MISSING_REASON: l("缺少理由", "Missing reason"), EXTRA_REASON: l("多报理由", "Extra reason"),
  };
  const group: Record<string, string> = {
    OPERATION_HOLDS: l("存在单笔待办", "Operation holds"),
    OMITTED_ORIGINALS: l("新版漏列原件", "Omitted originals"),
    SCOPE_INCOMPLETE: l("登记范围不完整或不符", "Incomplete or conflicting scope"),
  };
  const render = (issue: Issue) => <li key={[issue.record, issue.operation, issue.code, issue.reason].join(":")}>
    <strong>{labels[issue.code]}</strong> · {issue.operation === "GROUP" ? l("整组", "Group") : <code>{issue.operation}</code>}
    {issue.reason && <p>{group[issue.reason] ?? explain(issue.reason)} · <code>{issue.reason}</code></p>}
    {issue.record && <p>{l("执行记录", "Execution record")} <code>{issue.record}</code></p>}
  </li>;
  async function append(files: File[]) {
    if (!files.length) return;
    if (files.length + answers.length > maxAnswers) {
      setError(l("最多 12 版。", "Up to 12 versions."));
      return;
    }
    setBusy(true);
    const added: Answer[] = [];
    try {
      for (const file of files) added.push(await previewAnswer(file, sheet));
      setAnswers([...answers, ...added]);
      setError("");
    } catch {
      setError(l("本次选择未加入。请检查答卷、三项指纹和漏答。", "Selection not added. Check answers, pins and missing rows.")
        + " " + files[added.length].name);
    } finally {
      setBusy(false);
    }
  }
  const save = regressionCommand(sheet, [], zh);
  const check = answers.length > 0 && !busy && !error && regressionCommand(sheet, answers, zh);
  return <details className="wb-regression wb-recompute">
    <summary>{l("用这组调查复测多版判断", "Retest decisions across versions")}</summary>
    <p>{l("先保存已核验判断，升级后再用同一组原件复测。也可以让工具填写空白答卷。网页按清单预览，终端会从原件重算。",
      "Save verified decisions, then retest after an upgrade. Tools can also fill in a blank sheet. This preview uses lists. The terminal rebuilds from originals.")}</p>
    <p><strong>{sheet.group.manual ? l("整组需人工", "Group review required") : l("整组预览无待办", "No group hold in preview")}</strong>
      {" · "}{l("判断一致也不授权重试。", "A match does not authorize retry.")}</p>
    <details>
      <summary>{l("保存判断或填写答卷", "Record decisions or prepare an answer")}</summary>
      {save && <CopyVerificationCommand command={save} label={l} previewAfterButton
        copyLabel={l("复制保存判断命令", "Copy record command")} />}
      <button type="button" onClick={() => downloadEvidence(blankSheet(sheet), "session-decisions.json")}>
        {l("下载空白答卷", "Download blank sheet")}</button>
      <p>{l("每笔和整组都要填 manual（需人工为 true，否则 false）和 reasons（理由代码数组，无理由填 []）。",
        "Fill manual (true for review, false otherwise) and reasons (array of codes, [] if none) for each operation and the group.")}</p>
      {[...groupReasons, ...actionReasons].map(reason => <p key={reason}><code>{reason}</code> · {group[reason] ?? explain(reason)}</p>)}
    </details>
    <p>{l("按版本顺序加入答卷，最多 12 版。顺序有误请清空重选。请另行核对各版来源和指纹。",
      "Add up to 12 answers in version order. Clear to reorder. Confirm origin and digests independently.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("加入答卷", "Add answers")}
        <input type="file" multiple disabled={busy} onChange={event => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          void append(files);
        }} /></label>
      <button type="button" disabled={busy} onClick={() => { setAnswers([]); setError(""); }}>
        {l("清空答卷", "Clear answers")}</button>
    </div>
    {error && <p role="alert" className="wb-alert">{error}</p>}
    {answers.map((answer, index) => {
      const delta = index ? changes(answers[index - 1], answer) : null;
      return <details key={index} open={index === answers.length - 1}>
        <summary>{l("第 " + (index + 1) + " 版", "Version " + (index + 1))}
          {" · "}{l("偏差", "Differences")} {answer.issues.length} · <bdi>{answer.name}</bdi></summary>
        <p>{l("答卷待人工", "Answer holds")} {answer.count} · SHA-256 <code>{answer.hash}</code></p>
        {delta && <details>
          <summary>{l("新增", "Introduced")} {delta.introduced.length} · {l("修复", "Resolved")} {delta.resolved.length}</summary>
          {delta.introduced.length > 0 && <><strong>{l("新增", "Introduced")}</strong><ul>{delta.introduced.map(render)}</ul></>}
          {delta.resolved.length > 0 && <><strong>{l("修复", "Resolved")}</strong><ul>{delta.resolved.map(render)}</ul></>}
        </details>}
        <ul>{answer.issues.map(render)}</ul>
      </details>;
    })}
    {check && <CopyVerificationCommand key={check} command={check} label={l} previewAfterButton
      copyLabel={l("复制批量复测命令", "Copy batch retest command")} />}
  </details>;
}
