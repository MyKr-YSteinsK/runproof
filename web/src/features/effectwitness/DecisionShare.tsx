import type { Handout } from "./decisionFiles";
import type { Label } from "./DecisionExercise";
import { prepareSheet } from "./decisionPages";
import { prepareTask } from "./decisionTask";
import { downloadEvidence } from "./evidenceDownload";
import { useFileCheck } from "./DecisionInput";

export function DecisionShare({ input, l, refunds = false }: { input: Handout; l: Label; refunds?: boolean }) {
  const sheet = useFileCheck<Awaited<ReturnType<typeof prepareSheet>>>();
  const task = useFileCheck<Awaited<ReturnType<typeof prepareTask>>>();
  const outcome = sheet.outcome;
  return <details className="dq-files" onToggle={event => {
    if (!event.currentTarget.open) return;
    if (outcome.status === "idle" || outcome.status === "error") void sheet.check(() => prepareSheet(input, refunds));
    if (!refunds && (task.outcome.status === "idle" || task.outcome.status === "error")) void task.check(() => prepareTask(input));
  }}>
    <summary>{l("把同一套题交给其他人或 Agent", "Share the same questions with another person or Agent")}</summary>
    {refunds ? <p>{l("只分享匿名题面。请另行发送所选文件的指纹，收到建议后点「核对答卷」。",
      "Share the public handout only. Send the file digest separately and use Check replies when answers arrive.")}</p> : <p>{l("请勿发送原始记录或授予工具权限。另行发送所选文件的指纹，收回答卷和答卷指纹后点“核对收到的答卷”。",
      "Keep originals private. Grant no tool access. Send the chosen file’s fingerprint separately. Use Check files when replies and their fingerprints arrive.")}</p>}
    <div className="dq-distribute">
      <section>
        <h3>{l("给其他人", "For a person")}</h3>
        <p>{l("先核对指纹，再用浏览器离线打开题页。全部选完后下载答卷。",
          "Check the fingerprint before opening the page offline in a browser. Save the answers after all cases.")}</p>
        {outcome.status === "ready" ? <>
          <button type="button" id="dq-sheet" onClick={() =>
            downloadEvidence(outcome.data.file, "questions-" + outcome.data.pin.slice(0, 12) + ".html", "text/html")}>
            {l("下载离线题页", "Download offline worksheet")}</button>
          <code>SHA-256 {outcome.data.pin}</code>
        </> : <p role="status">{outcome.status === "error"
          ? l("题页生成失败，请收起后重试。", "Could not prepare the page. Close and reopen to try again.")
          : l("正在制作题页…", "Preparing worksheet…")}</p>}
      </section>
      {!refunds && <section>
        <h3>{l("给外部 Agent", "For an external Agent")}</h3>
        <p>{l("一份文件含题目和空白答卷。只填六个 action，单独返回 reply_template 对象。",
          "One file contains the questions and a blank reply. Fill six action fields and return only the reply_template object.")}</p>
        {task.outcome.status === "ready" ? <TaskFile file={task.outcome.data.file} pin={task.outcome.data.pin} l={l} />
          : <p role="status">{task.outcome.status === "error" ? l("任务文件不可用。", "Task file unavailable.")
            : l("正在生成任务…", "Preparing task…")}</p>}
      </section>}
      <section>
        <h3>{refunds ? l("给 Agent 或工作台", "For an Agent or workbench") : l("给现有工具", "For existing tools")}</h3>
        {refunds && <p>{l("每个匿名编号只填一个动作。不要附加说明或评分。",
          "Map each anonymous ID to one action. Include no commentary or scores.")}</p>}
        <p>{l("用 RunProof 命令行或其他工作台时，发送原题面和对应指纹。",
          "For a RunProof command or another workbench, send the original questions and their fingerprint.")}</p>
        <button type="button" id="dq-export" onClick={() => downloadEvidence(input.file, "questions.json")}>
          {l("下载题面 JSON", "Download questions JSON")}</button>
        <code>SHA-256 {input.pin}</code>
      </section>
    </div>
  </details>;
}

function TaskFile({ file, pin, l }: { file: Blob; pin: string; l: Label }) {
  return <>
    <button type="button" id="dq-task" onClick={() => downloadEvidence(file, "agent-task.json")}>
      {l("下载 Agent 任务", "Download Agent task")}</button>
    <code>SHA-256 {pin}</code>
  </>;
}
