import { useState } from "react";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { downloadEvidence } from "./evidenceDownload";
import { engines, pairCommand, pairName, strategies, type Engine, type Strategy } from "./refundPairModel";
import { comparePairs, type Retest, type RetestResult } from "./refundRetestModel";

const names = { python: "Python", openjiuwen: "openJiuwen", langgraph: "LangGraph", "pydantic-ai": "Pydantic AI" };

function policy(value: Strategy, l: Label) {
  return {
    readback: l("按读回判断", "Readback"),
    "always-continue": l("总是继续", "Always continue"),
    "control-hold-rollback": l("回滚也转人工", "Hold even after rollback"),
    "control-retry-unread-refund": l("结果不明仍重试", "Retry when unresolved"),
  }[value];
}

function Commands({ pin, l, resume }: { pin: string; l: Label; resume?: RetestResult["report"]["pair"] }) {
  const [engine, change] = useState<Engine>(resume?.run.engine ?? "python");
  const [strategy, select] = useState<Strategy>(resume?.run.strategy ?? "readback");
  const file = pairName(pin);
  const command = pairCommand(pin, engine, strategy, resume?.file_sha256);
  return <details id={resume ? "pair-resume" : "pair-command"}>
    <summary>{resume ? l("从专项继续，只补整批", "Resume with the full batch only") : l("用一条本地命令作答", "Run one local command")}</summary>
    <p>{l("在项目或接收目录运行 PowerShell。将题面保存到下方路径。把 $py 设为已安装的 Python 解释器完整路径，框架模式需使用对应环境。",
      "Open PowerShell in the project or received app. Save the task below. Set $py to the installed interpreter path for the selected environment.")}</p>
    <code>.local/{file}</code>
    {resume ? <p>{l("另将已核对的专项记录复制为 .local/focused.json，使用相同版本和设置。输出保存到新目录。",
      "Also copy the checked checkpoint to .local/focused.json. Use matching versions and settings. Results go to a new directory.")}</p> :
    <div className="pair-options">
      <label>{l("作答方式", "Engine")}
        <select id="pair-engine" value={engine} onChange={e => change(e.target.value as Engine)}>
          {engines.map(v => <option key={v} value={v}>{names[v]}</option>)}
        </select>
      </label>
      <label>{l("固定策略", "Fixed policy")}
        <select id="pair-policy" value={strategy} onChange={e => select(e.target.value as Strategy)}>
          {strategies.map(v => <option key={v} value={v}>{policy(v, l)}</option>)}
        </select>
      </label>
    </div>}
    <p>{l("命令只生成建议，不调用模型或执行退款。控制策略会故意给出错误建议。第一行输出是结果目录。",
      "Offline suggestions only. No model calls or refunds. Control policies deliberately make mistakes. The first output line gives the directory.")}</p>
    <CopyVerificationCommand key={command} command={command} label={l} copyLabel={l("复制命令", "Copy command")}
      copiedLabel={l("已复制。", "Copied.")} />
  </details>;
}

type Comparison = Awaited<ReturnType<typeof comparePairs>>;
type ShowResult = (result: RetestResult) => React.ReactNode;

function RunComparison({ rows, l, children }: { rows: Comparison; l: Label; children: ShowResult }) {
  const [active, select] = useState(0);
  return <>
    {rows.length > 1 && <>
      <p>{l("选择一次运行，查看错题并下载该次核对单。相同选择不能证明独立来源。",
        "Select a run to inspect errors and save its record. Matching choices do not establish independent sources.")}</p>
      <div id="pair-list" role="group" aria-label={l("同题复测结果", "Runs on this task")}>
        {rows.map(({ result, run, same, retries, unknown }, i) => {
          const { focus, full } = result.report;
          return <button key={run.pair_id} id={"pair-row-" + (i + 1)} type="button"
            aria-pressed={active === i} onClick={() => select(i)}>
            <strong>{i + 1} · {names[run.engine]}</strong>
            <span>{policy(run.strategy, l)}</span>
            <b>{l("专项", "Focused")} {focus.matched}/{focus.requests}</b>
            {full ? <>
              <b>{l("整批", "Full batch")} {full.matched}/{full.requests}</b>
              <span className={full.outside_errors.length ? "rr-warn" : ""}>
                {l("专项外错题", "Errors outside focus")} · {full.outside_errors.length}
              </span>
              <span className={retries ? "rr-warn" : ""}>{l("结果不明仍建议重试", "Unresolved retries")} · {unknown ?
                `${retries}/${unknown}` : l("无样本", "No cases")}</span>
              {same && <span>{l(`整批选择与第 ${same} 份相同`, `Same full choices as run ${same}`)}</span>}
            </> : <b className="rr-warn">{l("整批尚未核对", "Full batch unchecked")}</b>}
          </button>;
        })}
      </div>
    </>}
    <div key={rows[active].run.pair_id}>{children(rows[active].result)}</div>
  </>;
}

function runError(code: string, l: Label) {
  switch (code) {
    case "PAIR_TASK": return l("任务与当前题面或原答卷顺序不符，请核对来源。", "Task mismatch. Check the handout and original reply order.");
    case "PAIR_REPEATED": return l("运行编号重复。请只保留这次运行的一份记录。", "Repeated run ID. Keep only one record of this run.");
    case "PAIR_INVALID": return l("记录不完整、步骤混用或与声明的固定策略不符。请取回原文件。",
      "Incomplete or mixed record, or inconsistent with the declared policy. Recover the original file.");
    default: return errorMessage(code, l);
  }
}

export function PairForm({ plan, l, children }: { plan: Retest; l: Label; children: ShowResult }) {
  const [files, set] = useState<PinnedFile[]>([{ pin: "" }]);
  const { outcome, check, reset } = useFileCheck<Comparison>();
  const { task } = plan;
  const [slot, issue] = outcome.status === "error" ? outcome.code.split("/") : [];
  const change = (next: PinnedFile[]) => { reset(); set(next); };
  const enabled = outcome.status !== "busy" && files.every(v => v.file && v.pin.trim());
  return <div className="pair-work">
    <p>{l("交给答题方一份匿名任务，包含专项和整批题面。只分享任务文件，指纹另行传递。",
      "Share one anonymous task with both handouts. Send its digest separately.")}</p>
    <button type="button" id="pair-task" onClick={() => downloadEvidence(task.file, pairName(task.pin))}>
      {l("下载成对任务", "Download paired task")}</button>
    <code id="pair-pin">{task.pin}</code>
    <Commands l={l} pin={task.pin} />
    {files.map((file, i) => <DecisionInput key={i} name={i ? "pair-source-" + (i + 1) : "pair-source"}
      title={i ? l(`运行记录 ${i + 1}`, `Run record ${i + 1}`) : l("收回 pair.json 或未完成的 focused.json", "Returned pair.json or partial focused.json")}
      l={l} value={file} change={v => change(files.map((old, j) => i === j ? v : old))} />)}
    <div className="dq-filter">
      {files.length < 3 && <button id="pair-add" type="button" onClick={() => change([...files, { pin: "" }])}>
        {l("增加一次同题运行", "Add another run")}
      </button>}
      {files.length > 1 && <button id="pair-remove" type="button" onClick={() => change(files.slice(0, -1))}>
        {l("移除最后一份", "Remove last")}
      </button>}
      <button type="button" id="pair-check" disabled={!enabled} onClick={() => void check(() => comparePairs(plan, files))}>
        {files.length > 1 ? l("核对并比较", "Check and compare") : l("核对运行记录", "Check run record")}
      </button>
    </div>
    {issue && <p role="alert" id="pair-error">{l(`第 ${slot} 份`, `Record ${slot}`)} · {runError(issue, l)}</p>}
    {outcome.status === "ready" && <RunComparison rows={outcome.data} l={l}>{children}</RunComparison>}
  </div>;
}

export function PairDetails({ plan, result, l }: { plan: Retest; result: RetestResult; l: Label }) {
  const stamp = result.report.pair;
  if (!stamp) return null;
  const { run, resumed_from } = stamp;
  return <div id="pair-details">
    <b>{names[run.engine]} {run.sdk_version ?? run.python_version} · {policy(run.strategy, l)} · {resumed_from ?
      l("从专项恢复", "Resumed") : result.report.full ? l("已交两份", "Both replies received") : l("只收到专项", "Focused reply only")}</b>
    <p>{l("选择与记录所写的固定策略一致。仅凭文件不能证明实际运行环境或作者。",
      "Choices match the declared fixed policy. Files alone cannot establish the actual environment or author.")}</p>
    <code>{l("运行编号", "Run ID")} · {run.pair_id}</code>
    {resumed_from && <code>{l("原专项指纹", "Checkpoint digest")} · {resumed_from}</code>}
    {!result.report.full && <Commands l={l} pin={plan.task.pin} resume={stamp} />}
  </div>;
}
