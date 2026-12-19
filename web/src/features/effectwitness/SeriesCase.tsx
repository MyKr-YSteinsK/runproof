import { useI18n } from "../../i18n";
import { batchEvidenceGuidance } from "./batchEvidenceGuidance";
import { observationsFor } from "./requestHistory";
import type { SeriesRow } from "./seriesModel";

const verdicts: Record<SeriesRow["verdict"], [string, string]> = {
  CONTRADICTORY_EVIDENCE: ["证据冲突", "Conflicting evidence"],
  ORIGINAL_IDENTITY_MISMATCH: ["原请求身份不同", "Different original requests"],
  ORIGINAL_IDENTITY_UNAVAILABLE: ["缺少原请求身份", "Identity unavailable"],
  REUSED_EVIDENCE: ["重复使用旧证据", "Reused evidence"],
  REOPENED: ["再次待人工", "Reopened"],
  PENDING: ["仍缺证据", "Evidence missing"],
  CONFIRMED_AFTER_REVIEW: ["补件后已确认", "Confirmed after review"],
  CONFIRMED_COMMITTED: ["保存已确认", "Save confirmed"],
  CONFIRMED_ROLLED_BACK: ["回滚已确认", "Rollback confirmed"],
  SAVED_EFFECTS_CONFIRMED: ["效果已确认", "Effects confirmed"],
};

export function decision(row: Pick<SeriesRow, "verdict">, zh: boolean) {
  return verdicts[row.verdict][zh ? 0 : 1];
}

export function domainName(row: SeriesRow) {
  return row.tool === "inspect_saved_request" ? "Reference Agent" : "ConfigCenter";
}

export function SeriesCase({ row }: { row: SeriesRow }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const last = row.lastSeen;
  const label = (i: number) => t("第 " + i + " 批", "Batch " + i);
  const state = (status?: string, reason?: string) => {
    if (status === "CONFIRMED_COMMITTED") return t("已写入", "Committed");
    if (status === "CONFIRMED_ROLLED_BACK") return t("已回滚", "Rolled back");
    if (status === "SAVED_EFFECTS_CONFIRMED") return t("效果已确认", "Effects confirmed");
    if (reason === "READBACK_UNAVAILABLE") return t("读回缺失", "No readback");
    return t("待核对", "Needs review");
  };
  const next = row.needed === "identity" ? t("核对原意图或会话与源码，分开处理不同的写入。",
      "Check the intent or session and source. Keep separate writes apart.")
    : row.needed === "distinct" ? t("缺件后只收到了旧证据。请取得能说明后续状态的独立读回。",
      "Only earlier evidence was supplied after the gap. Obtain a separate readback for the later state.")
    : row.needed ? batchEvidenceGuidance[locale].followUp[row.needed]
    : t("查看已确认的原件。沿用原请求，不要重新发起写入。", "Review the confirmed originals. Do not repeat the write.");
  const receipts = {
    RECORDED: t("上次出现时已列入人工回执，仍需核对。", "Last hold recorded. Review remains open."),
    UNLISTED: t("本批提供的回执中未列出这笔待办。", "This hold is absent from the supplied receipts for its batch."),
    UNCHECKED: t("最近一次待办未提供相应回执。", "No receipt supplied for the most recent hold."),
    NOT_PENDING: t("此笔已无待办。", "No hold on this request."),
    SERIES_REVIEW: t("需要跨批核对，单批回执无法解除。", "A single-batch receipt cannot clear this finding."),
  };
  return <article className="sr-case" aria-labelledby="sr-current">
    <header><div><span className="sr-overline">{domainName(row)}</span><h2 id="sr-current" tabIndex={-1}>{row.request}</h2></div>
      <strong className={"sr-state " + (row.manual ? "is-held" : "is-clear")}>
        {row.manual ? t("暂停相关写入", "Hold affected writes") : t("查阅已确认原件", "Review confirmed evidence")}
      </strong></header>
    <div className={"sr-next " + (row.manual ? "is-held" : "is-clear")}>
      <strong>{decision(row, zh)}</strong>
      {row.conflicts.length > 0 && <span> · {row.conflicts.map(label).join(zh ? "、" : ", ")}</span>}
      <p>{next}</p>
      {row.manual && <b>{t("不要重发原请求。", "Do not replay the request.")}</b>}
    </div>
    <div className="sr-subhead"><h3>{t("每次交班看到了什么", "Evidence at each handoff")}</h3>
      <span>{t("按交接顺序", "In supplied order")}</span></div>
    <ol className="sr-track">
      {row.batches.map((item, index) => {
        const i = index + 1;
        const conflict = row.conflicts.includes(i);
        const recorded = row.records.filter(r => r.batch === i).length;
        return <li key={i} id={"sr-batch-" + i} tabIndex={-1}
          className={!item ? "is-absent" : conflict ? "is-conflict" : item.manual ? "is-hold" : ""}>
          <div className="sr-round">{label(i)} {conflict && <b>{t("冲突", "Conflict")}</b>}</div>
          {observationsFor(row.tool, item).map(step => {
            if (step.kind === "ABSENT") return <div key={step.kind}><strong>{t("未列入", "Not listed")}</strong>
              <p>{t("本批无此请求。", "No entry in this batch.")}</p></div>;
            return <div key={step.kind} className="sr-observation">
              {step.kind !== "ORIGINAL" && <span>{step.kind === "SUPPLEMENT" ? t("补件", "Supplement")
                : t("补件不匹配", "Unmatched supplement")}</span>}
              <strong>{state(step.status, step.reason)}</strong>
              {step.versions && <dl>{[t("写入前", "Before"), t("本次写入", "Written"), t("快照版本", "Snapshot")].map((name, j) =>
                <div key={j}><dt>{name}</dt><dd>{step.versions![j]}</dd></div>)}</dl>}
              {step.effects?.map((effect, j) => <p key={j}>{effect}</p>)}
            </div>;
          })}
          {recorded > 0 && <small>{t("回执记录", "Receipt records")} × {recorded}</small>}
        </li>;
      })}
    </ol>
    {last !== row.batches.length && <p className="sr-attention">{t("最后出现于", "Last seen in ")}{label(last)}
      {t("。后续未列入，不能据此认定已解决。", ". Omission alone cannot resolve a hold.")}</p>}
    {row.repeats.map((group, i) => <p className="sr-attention" key={i}>
      {group.map(label).join(zh ? "、" : ", ")}{t("复用了同一份证据。", " use the same evidence.")}</p>)}
    <p className="sr-hold-note">{receipts[row.receipt]} {row.records.length > 0 &&
      t("回执仅表示记录了跟进，无法证明接手人身份。", "A receipt records follow-up. It does not establish the operator’s identity.")}</p>
    <details className="sr-details"><summary>{t("逐批核对来源与回执", "Inspect evidence and receipt hashes")}</summary>
      {row.batches.map((item, i) => item && <section key={i}>
        <h4>{label(i + 1)}</h4>
        {observationsFor(row.tool, item).map(s => <p key={s.kind}><code>{s.kind} · {s.status} {s.reason}</code></p>)}
        {Object.entries({ "entry.json": item.entrySha256, ...item.files }).map(([file, pin]) =>
          <p key={file}>{file} <code>{pin}</code></p>)}
        {row.records.filter(r => r.batch === i + 1).map(r => <p key={r.sha256}>
          {t("人工回执", "Manual receipt")} <code>{r.sha256}</code></p>)}
      </section>)}
    </details>
  </article>;
}
