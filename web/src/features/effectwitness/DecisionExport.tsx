import type { Label } from "./DecisionExercise";
import type { Handout, Reply } from "./decisionFiles";
import type { OfflinePage } from "./decisionPages";
import { prepareReview, type ReviewKind } from "./decisionVerdict";
import { downloadEvidence } from "./evidenceDownload";
import { useFileCheck } from "./DecisionInput";

export function DecisionExport({ input, replies, l, kind = "ordinary" }: {
  input: Handout; replies: Reply[]; l: Label; kind?: ReviewKind;
}) {
  const ordered = kind === "versions";
  const peers = kind === "peers";
  const { check, outcome } = useFileCheck<OfflinePage>();
  return <details className="dq-export" onToggle={event => {
    if (event.currentTarget.open && (outcome.status === "idle" || outcome.status === "error")) {
      void check(() => prepareReview(input, replies, kind));
    }
  }}>
    <summary>{ordered ? l("保存整份改版报告和原答卷", "Save the version report with all replies")
      : peers ? l("保存横向对照和三份原答卷", "Save peer review with three replies") : l("保存判读和原始答卷", "Save the review and original answers")}</summary>
    <p>{l("文件内含完整答卷和原运行摘要。请将指纹单独交给收件人，使用两组原件复算后再打开。",
      "Includes the full answers and a summary of prior runs. Send the fingerprint separately. Recompute from both original sources before opening.")}</p>
    {outcome.status === "ready" ? <>
      <button type="button" className="dq-next" id={ordered ? "dv-verdict" : "dq-verdict"} onClick={() =>
        downloadEvidence(outcome.data.file, (ordered ? "versions-" : peers ? "peers-" : "review-") + outcome.data.pin.slice(0, 12) + ".html", "text/html")}>
        {ordered ? l("下载改版报告", "Download version report") : l("下载复核页", "Download review")}</button>
      <code>SHA-256 {outcome.data.pin}</code>
    </> : <p role="status">{outcome.status === "error"
      ? l("无法生成完整复核页。请重新核对答卷和来源。", "Review unavailable. Recheck the answers and sources.")
      : l("正在核对原答卷…", "Checking the original answers…")}</p>}
  </details>;
}
