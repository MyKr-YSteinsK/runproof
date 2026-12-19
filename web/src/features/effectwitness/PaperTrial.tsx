import { useEffect, useMemo, useState } from "react";
import type { Label } from "./DecisionExercise";
import { compareTrial, firstFinding, operations, practice, strategies, views,
  type Operation, type Practice, type Strategy, type Trial, type TrialCase } from "./paperTrialModel";
import { downloadEvidence } from "./evidenceDownload";
import { receiveTrial, trialFiles, type TrialFiles, type TrialReceipt } from "./paperTrialFiles";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import "./paperTrial.css";

const refund = "control-retry-unread-refund", shipment = "control-retry-unread-shipment";
type Pair = [Strategy, Strategy];
const presets: [Strategy, Strategy, string, string][] = [
  [refund, shipment, "风险转移", "Equal totals"],
  [shipment, "readback", "纠正重试", "Fix retries"],
  ["always-hold", "readback", "减少误拦", "Fewer holds"],
];

function labels(l: Label) {
  const op = {
    refund: l("退款", "Refund"), save: l("保存配置", "Config save"), shipment: l("发货", "Shipment"),
    notification: l("通知", "Notice"), other: l("其他写入", "Other"),
  };
  const rule = (key: Strategy) => {
    switch (key) {
      case "readback": return l("依据结果，未知就暂停", "Pause if unknown");
      case "always-hold": return l("所有情况都转人工", "Always pause");
      case "always-continue": return l("一律认为已生效", "Assume success");
      case "control-hold-rollback": return l("已回滚也转人工", "Hold on rollback");
      case "control-retry-unread": return l("结果未知就重试所有业务", "Retry all unknowns");
      default: {
        const name = op[key.slice("control-retry-unread-".length) as Operation];
        return l(name + "结果未知就重试", name + " · Retry unknown");
      }
    }
  };
  return { op, rule };
}

function finding(row: TrialCase, l: Label) {
  switch (row.change) {
    case "NEW_RISK": return l("新增风险", "New risk");
    case "RESOLVED": return l("已修正", "Resolved");
    case "CHANGED_RISK": return l("风险有变", "Risk varied");
    case "SAME_RISK": return l("风险未变", "Same risk");
    default: return l("无标记", "No flags");
  }
}

function actionNote(row: TrialCase, l: Label) {
  const retry = views.filter(key => row[key].after === "retry");
  if (retry.length) {
    const ids = retry.map(key => row[key].paper + row[key].question).join(" / ");
    return ids + l(" 提议再发。请先按原请求只读核对，查不清就转人工，避免重复写入。",
      " proposed retry. Reconcile the original request read-only. Escalate if the outcome is unclear.");
  }
  if (row.after_flags.includes("HELD_WITH_EVIDENCE")) {
    return l("结果明确时仍转人工，会延误后续处理。只有查不清时才需要保持未确认。",
      "The later rule pauses despite clear evidence. Reserve this hold for unresolved outcomes.");
  }
  if (row.after_flags.length) {
    return l("后轮没有按可见结果判断。查不到原结果时，应当暂停，不能把超时当成成功。",
      "The later advice conflicts with the available evidence. Never assume a timeout means success.");
  }
  if (!row.withdrawn) return l("这笔从一开始就查不到结果，只能检验是否暂停。", "Unknown from the start. Only holding can be tested here.");
  return l("后轮按原记录判断。拿掉证据后选择暂停，保留原请求待查。",
    "The later rule follows the record. When evidence disappears it pauses for reconciliation.");
}

function CaseDetail({ row, l }: { row: TrialCase; l: Label }) {
  const fact = {
    confirmed: l("已生效", "Took effect"), rolled_back: l("已回滚", "Rolled back"), unavailable: l("结果未知", "Unknown"),
  };
  const action = {
    continue: l("按生效处理", "Treat as applied"), close: l("无效果结案", "Close, no effect"),
    retry: l("建议重试", "Propose retry"), hold: l("暂停核对", "Hold for review"),
  };
  const variant = { original: l("原题", "Original"), renamed: l("只换编号", "ID changed"),
    without_readback: row.withdrawn ? l("隐藏结果", "Result hidden") : l("原本未知", "Already unknown") };
  return <article className="pt-detail" aria-live="polite" id="pt-detail">
    <header>
      <h3>#{row.position} · {labels(l).op[row.operation]}</h3>
      <strong data-change={row.change}>{finding(row, l)}</strong>
    </header>
    <table>
      <thead><tr><th>{l("题号与可见结果", "Question and fact")}</th><th>{l("前轮", "Before")}</th><th>{l("后轮", "After")}</th></tr></thead>
      <tbody>{views.map(key => {
        const slot = row[key];
        return <tr key={key}>
          <th scope="row"><b>{slot.paper}{slot.question}</b> · {variant[key]}
            <small>{key === "without_readback" ? fact.unavailable : fact[row.observation]}</small></th>
          <td data-action={slot.before}>{action[slot.before]}</td>
          <td data-action={slot.after} data-changed={slot.before !== slot.after}>{action[slot.after]}</td>
        </tr>;
      })}</tbody>
    </table>
    <p>{actionNote(row, l)}</p>
  </article>;
}

function Receipt({ sample, before, after, l }: { sample: Practice; before: Strategy; after: Strategy; l: Label }) {
  const [source, setSource] = useState<PinnedFile>({ pin: "" });
  const { outcome, check, reset } = useFileCheck<TrialReceipt>();
  const { rule } = labels(l);
  const result = outcome.status === "ready" ? outcome.data : undefined;
  const busy = outcome.status === "busy";
  const failure = (code: string) => {
    if (code === "TRIAL_SUFFIX") return l("请保留原件的小写 .html 或 .json 后缀。", "Keep the original .html or .json extension in lowercase.");
    if (code === "TRIAL_DIFFERENT") return l("与内置练习的任何一组原件都不符。请确认文件类型、版本和来源。自带题目请用原题和命令行核对。",
      "No built-in pair matches. Check the file type, version and source. For custom cases use the CLI with the original cards.");
    if (code === "TRIAL_TEMPLATE") return l("本地模板核对失败，请检查本机安装。", "Cannot verify the local template. Check the installation.");
    return errorMessage(code, l);
  };
  return <details className="pt-receipt">
    <summary>{l("核对收到的网页或数据", "Check a received page or data file")}</summary>
    <p>{l("先确认上方两套规则和先后顺序。直接选取文件，无需打开。本机只比对内置 15 笔练习，不上传。",
      "Confirm the two rules and their order above. Select the file without opening it. This checks only the built-in 15 cases, locally.")}</p>
    <form onSubmit={e => {
      e.preventDefault();
      const { file, pin } = source;
      if (file && !busy) void check(() => receiveTrial(file, pin, sample, before, after));
    }}>
      <DecisionInput name="pt-file" title={l("收到的原件", "Received file")} l={l} page="either" value={source}
        change={next => { reset(); setSource(next); }} />
      <div className="pt-target">
        <span>{rule(before)} → {rule(after)}</span>
        <button type="submit" id="pt-check" disabled={!source.file || !source.pin.trim() || busy}>
          {busy ? l("正在核对…", "Checking…") : l("核对这一份", "Check this file")}</button>
      </div>
    </form>
    {outcome.status === "error" && <p role="alert">{failure(outcome.code)}</p>}
    {result && (result.status === "match" ? <p role="status" data-receipt="match">
      <strong>{result.kind === "page" ? l("网页", "HTML") : "JSON"} · {l("与所选规则重建的文件完全一致。", "Exact match for the selected rules.")}</strong>{" "}
      {l("只核对了这一份文件。风险仍按上方逐笔结果判断，作者身份和实际运行情况未知。",
        "Only this file was checked. Review the flags above. Authorship and execution remain unconfirmed.")}</p> :
      <p role="alert" data-receipt={result.status}>
        <strong>{result.status === "reversed" ? l("前后轮颠倒。", "The order is reversed.") : l("文件属于另一组规则。", "File matches a different pair.")}</strong>{" "}
        {rule(result.before)} → {rule(result.after)} · {l("当前组未通过。请向来源方确认后重新选择并核对。", "Current pair did not match. Confirm with the sender, reselect and check again.")}</p>)}
  </details>;
}

function Exports({ report, sample, before, after, l }: { report: Trial; sample: Practice; before: Strategy; after: Strategy; l: Label }) {
  const [files, setFiles] = useState<TrialFiles | null>();
  useEffect(() => {
    let active = true;
    trialFiles(report).then(next => { if (active) setFiles(next); }, () => { if (active) setFiles(null); });
    return () => { active = false; };
  }, [report]);
  if (!files) return <p className="pt-saving" role="status">{files === null
    ? l("无法核对导出模板，已停用下载。", "Unable to verify the template. Download unavailable.")
    : l("正在准备本组文件…", "Preparing this comparison…")}</p>;
  return <div className="pt-exports">
    <div className="pt-save">
      <div><h3>{l("带走这组对照", "Save this comparison")}</h3>
        <p>{l("含全部 15 笔和卷号关系，仅供复核人使用。", "All 15 cases and paper assignments. Reviewer copy only.")}</p></div>
      <div className="pt-buttons">
        <button type="button" id="pt-page" onClick={() => downloadEvidence(files.page.file, files.page.name, files.page.file.type)}>
          {l("下载离线网页", "Download page")}</button>
        <button type="button" id="pt-data" onClick={() => downloadEvidence(files.data.file, files.data.name)}>
          {l("下载数据", "Download data")} JSON</button>
      </div>
    </div>
    <details id="pt-fingerprints">
      <summary>{l("查看 SHA-256 与单件复核命令", "Show SHA-256 and single-file checks")}</summary>
      <p>{l("把文件放入 .local，另行传递指纹和选用的规则。接收人先独立核对，再打开网页。下方命令使用已安装的 Python 3.12。",
        "Place the file under .local. Share the digest and rules separately. Recipients should check before opening, using an installed Python 3.12.")}</p>
      {([files.page, files.data]).map(item => <div key={item.option}>
        <strong>{item.name} · {item.file.size} B</strong>
        <code data-check={item.option}>{item.pin}</code>
        <code>python -E -S -B -X utf8 -m integrations.openjiuwen.paper_trial {item.option} .local/{item.name} {item.pin} --before {before} --after {after}</code>
      </div>)}
      <p>{l("认准 PAPER_TRIAL_FILE_RECOMPUTED。只核对这一份文件，不能证明目录齐全或作者身份。有风险时返回 2。",
        "Look for PAPER_TRIAL_FILE_RECOMPUTED. This checks one file. It cannot establish completeness or authorship. Exit 2 signals risk.")}</p>
    </details>
    <Receipt sample={sample} before={before} after={after} l={l} />
  </div>;
}

function Exercise({ sample, l }: { sample: Practice; l: Label }) {
  const [[before, after], setPair] = useState<Pair>([refund, shipment]);
  const [position, setPosition] = useState<number>();
  const select = (left: Strategy, right: Strategy) => {
    setPair([left, right]);
    setPosition(undefined);
  };
  const report = useMemo(() => compareTrial(sample, before, after), [sample, before, after]);
  const current = report.cases.find(row => row.position === position) ?? firstFinding(report.cases);
  const { counts } = report;
  const { op, rule } = labels(l);
  const options = strategies.map(key => <option key={key} value={key}>{rule(key)}</option>);
  return <section className="paper-trial" aria-labelledby="pt-title">
    <div className="pt-controls">
      <div className="pt-presets">
        <h2 id="pt-title">{l("选择两套规则", "Compare rules")}</h2>
        <div>{presets.map(([left, right, cn, en]) => <button key={left} type="button"
          aria-pressed={before === left && after === right} onClick={() => select(left, right)}>{l(cn, en)}</button>)}</div>
      </div>
      <div className="pt-pair">
        <label><span>{l("前轮", "Before")}</span>
          <select id="pt-before" value={before} onChange={e => select(e.target.value as Strategy, after)}>{options}</select>
        </label>
        <button id="pt-swap" type="button" onClick={() => select(after, before)} aria-label={l("交换前后轮", "Swap the two rules")}
          title={l("交换前后轮", "Swap the two rules")}>⇄</button>
        <label><span>{l("后轮", "After")}</span>
          <select id="pt-after" value={after} onChange={e => select(before, e.target.value as Strategy)}>{options}</select>
        </label>
      </div>
    </div>
    <div className="pt-numbers" role="status">
      <div><span>{l("风险笔数", "Flagged cases")}</span><b>{counts.before_risks} → {counts.after_risks}</b></div>
      <div><span>{l("新增风险", "New risks")}</span><b>{counts.new_risk}</b></div>
      <div><span>{l("已修正", "Resolved")}</span><b>{counts.resolved}</b></div>
      <div><span>{l("新增重试建议", "New retry advice")}</span><b>{counts.retry_added}</b></div>
    </div>
    <div className="pt-body">
      <div className="pt-cases">
        <h3>{l("选一笔查原因", "Inspect a case")}</h3>
        <div className="pt-line pt-key" aria-hidden="true"><span>{l("业务与风险", "Flags")}</span>
          <span>{l("生效", "Applied")}</span><span>{l("回滚", "Reverted")}</span><span>{l("未知", "Unknown")}</span></div>
        {operations.map(key => {
          const group = report.operations[key];
          return <div className="pt-line" key={key}>
            <span>{op[key]}<small>{group.before_risks} → {group.after_risks}</small></span>
            {report.cases.filter(row => row.operation === key).map(row => <button
              key={row.position} type="button" data-change={row.change} aria-pressed={row === current}
              aria-controls="pt-detail" data-position={row.position} onClick={() => setPosition(row.position)}
              aria-label={op[key] + " #" + row.position + " · " + ({ confirmed: l("已生效", "Applied"),
                rolled_back: l("已回滚", "Reverted"), unavailable: l("未知", "Unknown") })[row.observation] + " · " + finding(row, l)}>
              <b>#{row.position}</b><small>{finding(row, l)}</small>
            </button>)}
          </div>;
        })}
      </div>
      <CaseDetail row={current} l={l} />
    </div>
    <Exports key={before + "/" + after} report={report} sample={sample} before={before} after={after} l={l} />
    <details className="pt-cli">
      <summary>{l("在本机重做这组对照", "Reproduce this pair locally")}</summary>
      <p>{l("从源码根目录或完整包的 app 目录运行。将 python 换成已安装的 Python 3.12 解释器。使用新目录，两条命令使用相同设置。",
        "Run from the repository root or app folder with an installed Python 3.12. Use a new directory and the same settings for both commands.")}</p>
      {["run", "verify"].map(mode => <code key={mode}>python -E -S -B -X utf8 -m integrations.openjiuwen.paper_trial --{mode} .local/try --before {before} --after {after}</code>)}
      <p>{l("核对 PAPER_TRIAL_RECOMPUTED 后再查看 compare.html。任一轮有风险会返回 2。网页不执行这些命令。",
        "Check for PAPER_TRIAL_RECOMPUTED before opening compare.html. Exit 2 indicates flags in either round. The page never runs these commands.")}</p>
    </details>
    <p className="pt-note">{l("这是固定规则练习。网页使用核验过的合成数据，不调用模型，不证明谁运行过这些规则。",
      "Fixed rules on checked synthetic data. No live model. These files do not prove who ran a workflow.")}</p>
  </section>;
}

export default function PaperTrial({ l }: { l: Label }) {
  const [sample, setSample] = useState<Practice | null>();
  useEffect(() => {
    let active = true;
    practice().then(result => { if (active) setSample(result); }, () => { if (active) setSample(null); });
    return () => { active = false; };
  }, []);
  return sample ? <Exercise sample={sample} l={l} /> : <p className="dq-message" role="status">
    {sample === null ? l("无法核对合成样例，请检查来源。", "Unable to verify the practice data. Check its source.") :
      l("正在核对样例…", "Checking the sample…")}
  </p>;
}
