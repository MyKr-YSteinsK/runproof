import { useState } from "react";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { downloadEvidence } from "./evidenceDownload";
import { engines, pairCommand, pairName, strategies, type Engine, type Strategy } from "./refundPairModel";
import { checkPair, type Retest, type RetestResult } from "./refundRetestModel";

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

export function PairForm({ plan, l, children }: {
  plan: Retest; l: Label; children: (result: RetestResult) => React.ReactNode;
}) {
  const [source, set] = useState<PinnedFile>({ pin: "" });
  const { outcome, check, reset } = useFileCheck<RetestResult>();
  const { task } = plan;
  const issue = outcome.status === "error" && outcome.code;
  return <div className="pair-work">
    <p>{l("交给答题方一份匿名任务，包含专项和整批题面。只分享任务文件，指纹另行传递。",
      "Share one anonymous task with both handouts. Send its digest separately.")}</p>
    <button type="button" id="pair-task" onClick={() => downloadEvidence(task.file, pairName(task.pin))}>
      {l("下载成对任务", "Download paired task")}</button>
    <code id="pair-pin">{task.pin}</code>
    <Commands l={l} pin={task.pin} />
    <DecisionInput name="pair-source" title={l("收回 pair.json 或未完成的 focused.json", "Returned pair.json or partial focused.json")}
      l={l} value={source} change={v => { reset(); set(v); }} />
    <button type="button" id="pair-check" disabled={outcome.status === "busy" || !source.file || !source.pin.trim()}
      onClick={() => void check(() => checkPair(plan, source))}>{l("核对运行记录", "Check run record")}</button>
    {issue && <p role="alert" id="pair-error">{issue === "PAIR_TASK" ?
      l("任务与当前题面或原答卷顺序不符，请核对来源。", "Task mismatch. Check the handout and original reply order.") :
      issue === "PAIR_INVALID" ? l("记录不完整、步骤混用或与声明的固定策略不符。请取回原文件。",
        "Incomplete or mixed record, or inconsistent with the declared policy. Recover the original file.") : errorMessage(issue, l)}</p>}
    {outcome.status === "ready" && children(outcome.data)}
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
