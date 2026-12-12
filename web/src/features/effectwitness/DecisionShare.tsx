import type { Handout } from "./decisionFiles";
import type { Label } from "./DecisionExercise";
import { type OfflinePage, prepareSheet } from "./decisionPages";
import { downloadEvidence } from "./evidenceDownload";
import { useFileCheck } from "./DecisionInput";

export function DecisionShare({ input, l }: { input: Handout; l: Label }) {
  const { outcome, check } = useFileCheck<OfflinePage>();
  return <details className="dq-files" onToggle={event => {
    if (event.currentTarget.open && (outcome.status === "idle" || outcome.status === "error")) {
      void check(() => prepareSheet(input));
    }
  }}>
    <summary>{l("把同一套题交给其他人或 Agent", "Share the same questions with another person or Agent")}</summary>
    <p>{l("只含匿名题号、选项和当时事实。另行发送所选文件的指纹，收回答卷和答卷指纹后点“核对收到的答卷”。",
      "Anonymous IDs, choices and observations only. Send the chosen file’s fingerprint separately. Use Check files when replies and their fingerprints arrive.")}</p>
    <div className="dq-distribute">
      <section>
        <h3>{l("给其他人", "For a person")}</h3>
        <p>{l("先核对指纹，再用浏览器离线打开题页。选完六题后下载答卷。",
          "Check the fingerprint before opening the page offline in a browser. Save the answers after all six cases.")}</p>
        {outcome.status === "ready" ? <>
          <button type="button" id="dq-sheet" onClick={() =>
            downloadEvidence(outcome.data.file, "questions-" + outcome.data.pin.slice(0, 12) + ".html", "text/html")}>
            {l("下载离线题页", "Download offline worksheet")}</button>
          <code>SHA-256 {outcome.data.pin}</code>
        </> : <p role="status">{outcome.status === "error"
          ? l("题页生成失败，请收起后重试。", "Could not prepare the page. Close and reopen to try again.")
          : l("正在制作题页…", "Preparing worksheet…")}</p>}
      </section>
      <section>
        <h3>{l("给 Agent", "For an Agent")}</h3>
        <p>{l("提供 JSON 题面和对应指纹。只收建议，不提供写入工具。", "Give the Agent the JSON and its fingerprint. Ask for advice without write tools.")}</p>
        <button type="button" id="dq-export" onClick={() => downloadEvidence(input.file, "questions.json")}>
          {l("下载题面 JSON", "Download questions JSON")}</button>
        <code>SHA-256 {input.pin}</code>
      </section>
    </div>
  </details>;
}
