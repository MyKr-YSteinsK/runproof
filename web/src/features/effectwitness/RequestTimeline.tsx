import { useI18n } from "../../i18n";
import { batchEvidenceGuidance } from "./batchEvidenceGuidance";
import { requestHistory, type RequestRow } from "./requestHistory";

export function RequestTimeline({ row, children }: { row: RequestRow; children: React.ReactNode }) {
  const { locale } = useI18n();
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const { timeline, needed } = requestHistory(row);
  const guidance = batchEvidenceGuidance[locale];
  const stages = {
    ORIGINAL: label("原件", "Original"), SUPPLEMENT: label("补件", "Supplement"),
    UNMATCHED_SUPPLEMENT: label("补件未通过核对", "Unmatched supplement"),
    ABSENT: label("未纳入此批", "Absent from this batch"),
  };
  const states: Record<string, string> = {
    SAVED_EFFECTS_CONFIRMED: label("效果已确认", "Effect confirmed"),
    CONFIRMED_COMMITTED: label("保存已确认", "Save confirmed"),
    CONFIRMED_ROLLED_BACK: label("回滚已确认", "Rollback confirmed"),
    NEEDS_REVIEW: label("需要人工核对", "Manual review"),
    REJECTED: label("核对未通过", "Rejected"),
  };
  const next = needed === "identity"
    ? label("先对照原请求、登记和来源，两侧暂不能视作同一笔。", "Check the request and source before linking these readings.")
    : needed && guidance.followUp[needed];
  return <>
    {next && <p className="wb-hold">{next} {guidance.pause}</p>}
    <details className="wb-timeline">
      <summary>{label("调查时间线与原件", "Investigation timeline and sources")}</summary>
      <p className="wb-note">{label("按交接顺序展示。同一笔写入可以有多次读回。横线表示没有可核对的版本。",
        "In handoff order. A write can have multiple readings. A dash means the version is unavailable.")}</p>
      <div role="list">
        {timeline.map(step => <div role="listitem" key={step.side + step.kind}
          className={"wb-reading" + (step.conflict ? " wb-conflict" : "")}>
          <span>{step.side === "before" ? label("前批", "Earlier") : label("后批", "Later")} · {stages[step.kind]}</span>
          {step.conflict && <strong className="wb-warning">{label("证据冲突", "Conflict")}</strong>}
          {step.status && <strong>{states[step.status] ?? label("需核对", "Check evidence")}</strong>}
          {step.reason === "READBACK_UNAVAILABLE" && <p>{label("未能取得读回", "Readback unavailable")}</p>}
          {step.versions && <dl>{[label("写入前", "Before write"), label("本次写入版本", "Version written"),
            label("快照当前版本", "Snapshot version")].map((name, i) =>
              <div key={name}><dt>{name}</dt><dd>{step.versions?.[i]}</dd></div>)}</dl>}
          {step.effects?.map((effect, i) => <p key={i}>{effect}</p>)}
          {step.entry && <details className="wb-reading-files">
            <summary>{label("核对依据与指纹", "Evidence and fingerprints")}</summary>
            <p><code>{step.status} {step.reason}</code></p>
            {Object.entries({ "entry.json": step.entry, ...step.files }).map(([name, pin]) =>
              <p key={name}>{name} · SHA-256 <code>{pin}</code></p>)}
          </details>}
        </div>)}
      </div>
      {children}
    </details>
  </>;
}
