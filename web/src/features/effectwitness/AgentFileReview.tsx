import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { AgentReplyFiles, replyDetail, sourceLabel } from "./AgentReplyFiles";
import { decision } from "./SeriesCase";
import { AgentOmission, AgentScopes } from "./AgentOmission";
import { openAgentComparison, OmissionMismatch } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";
import { type Difference, type ReplyReview, reviewReplies } from "./seriesReplyReview";

const problems: Record<Difference, [string, string]> = {
  FILE: ["文件或指纹不符", "File or digest mismatch"], FORMAT: ["文件格式不符", "Invalid reply format"],
  SOURCE: ["工具记录有误", "Invalid tool record"], DUPLICATE_SOURCE: ["重复来源", "Repeated source"],
  ORIGINALS: ["原件或档案不符", "Different kit or dossier"], GROUP: ["整组处置不符", "Group mismatch"],
  AUTHORITY: ["权限或来源声明不符", "Authority or issuer mismatch"],
  REQUEST: ["请求不符", "Wrong request"], FINDING: ["本笔结论不符", "Finding mismatch"],
  READBACK: ["读回记录不符", "Readback mismatch"], RECEIPT: ["回执不符", "Receipt mismatch"],
  FIELDS: ["多余字段", "Unexpected fields"],
};
const reasons: Record<string, Difference> = {
  INVALID_BATCH_COMPARISON_SHA256: "FILE", BATCH_COMPARISON_DIGEST_MISMATCH: "FILE", BATCH_COMPARISON_SIZE: "FILE",
  AGENT_GROUP_CHANGED: "GROUP", AGENT_DUPLICATE_SOURCE: "DUPLICATE_SOURCE", AGENT_WRONG_REQUEST: "ORIGINALS",
  AGENT_FINDING_CHANGED: "FINDING", AGENT_REPLY_CHANGED: "FILE", AGENT_AUTHORITY_CHANGED: "AUTHORITY",
};
type Props = { opened: OpenSeries; row: SeriesRow };
type Slot = { id: number; file?: File; pin: string };
type Review = Pick<ReplyReview, "comparison" | "checks" | "gap" | "mixed">;
type Mode = "comparison" | "replies";

function Result({ opened, row, result }: Props & { result: Review }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const { comparison, checks } = result;
  const failed = checks.filter(c => c.differences.length).length;
  const pending = opened.series.pending;
  return <section className="ar-result" data-status={comparison ? "matched" : "refused"}>
    <div role="status">
      <strong>{comparison ? t(comparison.reports.length + " 份回复均与材料相符", "All replies match · " + comparison.reports.length)
        : t(failed + " 份需要重查。请保留原件，暂缓交接。", (failed === 1 ? "One reply needs" : failed + " replies need") + " review. Keep the originals. Hold the handoff.")}</strong>
      <p>{row.request} · {decision(row, zh)} · {t("整组待人工 " + pending + " 笔，未授权重试。",
        pending + " on hold in this group. No retry authorized.")}</p>
    </div>
    {result.gap && <AgentOmission opened={opened} row={row} gap={result.gap} />}
    {result.mixed && <AgentScopes opened={opened} row={row} mixed={result.mixed} />}
    <ol>{checks.map(check => {
      const source = check.source && sourceLabel(check.source, zh);
      const reply = comparison?.reports[check.position - 1];
      return <li key={check.position} data-diff={check.differences.join(" ")}>
        <b>{source || t("未确认来源", "Source unknown")}</b>
        {reply && <span>{reply.version} {replyDetail(reply, zh)}</span>}
        {check.claimedPending !== undefined && <span>{t("声称待人工 ", "Claims on hold · ")}{check.claimedPending}</span>}
        <strong>{check.differences.length ? check.differences.map(code => t(...problems[code])).join(" · ") : t("相符", "Matches")}</strong>
      </li>;
    })}</ol>
    {comparison && <AgentReplyFiles opened={opened} row={row} result={comparison} />}
  </section>;
}

function FileForm({ opened, row, mode }: Props & { mode: Mode }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [slots, setSlots] = useState<Slot[]>([{ id: 0, pin: "" }]);
  const [result, setResult] = useState<Review>();
  const [error, setError] = useState<Difference | OmissionMismatch>();
  const [waiting, setWaiting] = useState(false);
  const revision = useRef(0);
  const next = useRef(1);
  function change(updated: Slot[]) {
    revision.current++;
    setResult(undefined);
    setError(undefined);
    setWaiting(false);
    setSlots(updated);
  }
  function edit(id: number, part: Partial<Slot>) {
    change(slots.map(slot => slot.id === id ? { ...slot, ...part } : slot));
  }
  const single = mode === "comparison";
  const ready = slots.every(s => s.file && s.pin.trim());
  async function submit() {
    if (!ready || waiting) return;
    const current = ++revision.current;
    setResult(undefined);
    setError(undefined);
    setWaiting(true);
    try {
      const inputs = slots.map(slot => ({ file: slot.file!, pin: slot.pin }));
      if (single) {
        const comparison = await openAgentComparison(opened, row, inputs[0].file, inputs[0].pin);
        if (current === revision.current) setResult({ comparison,
          checks: comparison.reports.map((r, i) => ({ position: i + 1, differences: [],
            source: r.source, claimedPending: comparison.facts.pending })) });
      } else {
        const checked = await reviewReplies(opened, row, inputs);
        if (current === revision.current) setResult(checked);
      }
    } catch (e) {
      const code = e instanceof Error ? e.message : "";
      if (current === revision.current) {
        setError(e instanceof OmissionMismatch ? e : Object.hasOwn(reasons, code) ? reasons[code] : "FORMAT");
      }
    } finally {
      if (current === revision.current) setWaiting(false);
    }
  }
  return <>
    <form onSubmit={event => { event.preventDefault(); void submit(); }}>
      {slots.map(({ id, pin }, index) => <div className="ar-slot" key={id}>
        <label>{single ? t("对照文件 JSON", "Comparison JSON") : t("回复 ", "Reply ") + (index + 1) + " · JSON"}
          <input type="file" accept=".json,application/json" onChange={event => edit(id, { file: event.target.files?.[0] })} />
        </label>
        <label>SHA-256{!single && " · " + (index + 1)}
          <input type="text" autoComplete="off" spellCheck={false} value={pin} placeholder={t("另行取得的 64 位指纹", "Separate 64-digit digest")}
            onChange={event => edit(id, { pin: event.target.value })} />
        </label>
        {slots.length > 1 && <button type="button" aria-label={t("移除回复 ", "Remove reply ") + (index + 1)}
          onClick={() => change(slots.filter(slot => slot.id !== id))}>{t("移除", "Remove")}</button>}
      </div>)}
      <div className="ar-controls">
        {!single && slots.length < 5 && <button type="button" onClick={() => change([...slots, { id: next.current++, pin: "" }])}>
          {t("+ 再加一份回复", "+ Add a reply")}</button>}
        <button type="submit" disabled={!ready || waiting}>{waiting ? t("正在核对…", "Checking…")
          : t("与本笔材料核对", "Check against this request")}</button>
      </div>
    </form>
    {error instanceof OmissionMismatch ? <AgentOmission opened={opened} row={row} gap={error.gap} />
      : error && <p role="alert">{t(...problems[error])}{t("。请确认请求号、完整原件和指纹，暂缓交接。",
        ". Check the request ID, complete kit and digest. Hold the handoff.")}</p>}
    {result && <Result result={result} opened={opened} row={row} />}
  </>;
}

export function AgentFileReview({ opened, row, expanded }: Props & { expanded: boolean }) {
  const { locale } = useI18n();
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  const [mode, setMode] = useState<Mode>("comparison");
  if (!opened.inventory) return <p className="ar-missing">{t("核对 Agent 回复需要打开整组原件。当前档案没有原件。",
    "To check Agent replies, open the complete kit. This dossier lacks originals.")}</p>;
  return <details className="ar-local" open={expanded}>
    <summary>{t("核对 Agent 回复", "Check Agent replies")} · {row.request}</summary>
    <p>{t("请选择这笔请求的对照文件，或来自不同工具的 1～5 份回复。每份都需要独立保留的指纹。只在本页核对。",
      "Use one comparison or 1–5 replies from different sources for this request. Supply each separately kept digest. Files stay here.")}</p>
    <div className="ar-kind" role="group" aria-label={t("核对材料", "Material to check")}>
      <button type="button" aria-pressed={mode === "comparison"} onClick={() => setMode("comparison")}>{t("一份对照", "Comparison")}</button>
      <button type="button" aria-pressed={mode === "replies"} onClick={() => setMode("replies")}>{t("逐份回复", "Separate replies")}</button>
    </div>
    <FileForm key={mode} opened={opened} row={row} mode={mode} />
    <p>{t("工具名和版本来自文件，无法证明执行者身份。业务结论请从原件重算。", "Tool and version claims cannot prove who ran them. Recompute from originals in the CLI.")}</p>
  </details>;
}
