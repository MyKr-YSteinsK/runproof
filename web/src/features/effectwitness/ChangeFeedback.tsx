import { useEffect, useRef, useState } from "react";
import { Icon } from "../../components/RunProofIcon";
import { canonicalChange, maxChangeBytes, postChange, proposals, type ChangeCase, type ChangeReport, type Finding } from "./changeReviewApi";
import "./changeFeedback.css";

const schema = "runproof.change-feedback.v1";
const sources = ["receipt", "history", "current"] as const;
type Source = typeof sources[number];
type Proposal = ChangeCase["proposal"];
type Row = {
  id: string; original: Proposal; challenge: Source | "retry" | "hold" | null;
  steps: { action: Source | Proposal; input_sha256: string; result: unknown }[];
  proposal: Proposal | null; outcome: "kept" | "confirmed" | "held" | "unresolved";
  grounded: boolean; review: Finding;
};
type Feedback = {
  engine: "rules" | "external"; rows: Row[];
  summary: { supported_before: number; confirmed: number; held: number; unresolved: number; reads: number };
};

// The host checks evidence and replays every step. Bind the displayed comparison to this batch.
function checked(raw: string, report: ChangeReport): Feedback {
  const data = JSON.parse(raw);
  if (data?.schema !== schema || !["rules", "external"].includes(data.engine) ||
      data.writes_authorized !== false || data.new_provider_requests !== 0 ||
      data.input_sha256 !== report.input_sha256 || !Array.isArray(data.rows) ||
      data.rows.length !== report.rows.length || raw !== canonicalChange(data)) throw Error("INVALID");
  const totals = { supported_before: 0, confirmed: 0, held: 0, unresolved: 0, reads: 0 };
  data.rows.forEach((row: Row, i: number) => {
    const before = report.rows[i];
    if (row?.id !== before.id || row.original !== report.input.cases[i].proposal ||
        row.review?.id !== row.id || !Array.isArray(row.steps) ||
        canonicalChange({ ...row.review, assessment: before.assessment }) !== canonicalChange(before)) throw Error("INVALID");
    if (before.assessment === "supported") {
      if (row.outcome !== "kept" || row.challenge !== null || row.proposal !== null || row.steps.length ||
          row.grounded !== true || row.review.assessment !== before.assessment) throw Error("INVALID");
      totals.supported_before++;
      return;
    }
    const reads = row.steps.slice(0, -1).map(step => step.action);
    const outcome = !row.grounded ? "unresolved" : row.proposal === "hold" ? "held" : "confirmed";
    if (!row.challenge || ![...sources, "retry", "hold"].includes(row.challenge) ||
        !row.proposal || !proposals.includes(row.proposal) || row.steps.at(-1)?.action !== row.proposal ||
        reads.some(a => !sources.includes(a as Source)) || new Set(reads).size !== reads.length ||
        typeof row.grounded !== "boolean" || row.outcome !== outcome ||
        (row.grounded && (row.review.assessment !== "supported" || row.proposal === "retry"))) throw Error("INVALID");
    totals.reads += reads.length;
    totals[outcome]++;
  });
  if (canonicalChange(data.summary) !== canonicalChange(totals)) throw Error("INVALID");
  return data;
}

export async function checkFeedback(report: ChangeReport, signal: AbortSignal, file?: File) {
  let original: string | undefined;
  let trace;
  if (file) {
    if (file.size > maxChangeBytes) throw Error("SIZE");
    original = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
    signal.throwIfAborted();
    trace = checked(original, report);
  }
  const raw = await postChange(JSON.stringify({ feedback: report.input, trace }), signal);
  signal.throwIfAborted();
  if (original !== undefined && raw !== original) throw Error("INVALID");
  const data = checked(raw, report);
  if (!file && data.engine !== "rules") throw Error("INVALID");
  return { data, raw, imported: !!file };
}

type Props = {
  report: ChangeReport; index: number; zh: boolean; proposal: Record<Proposal, string>;
  download: (raw: string, name: string) => void; onJump: (index: number) => void;
};

export function FeedbackResult({ data, imported, index, zh, proposal, onJump }: Pick<Props, "index" | "zh" | "proposal" | "onJump">
  & { data: Feedback; imported: boolean }) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const row = data.rows[index];
  const counts = data.summary;
  const reason = {
    receipt: t("核对回执能否对应原请求", "Match the receipt to the original request"),
    history: t("核对原版本及写入值", "Check the original revision and values"),
    current: t("区分原提交与当前状态", "Separate the commit from the current state"),
    retry: t("禁止重发，先查原操作", "Retry prohibited. Check the original change"),
    hold: t("核查是否有必要停手", "Check whether a hold is needed"),
  };
  const result = {
    kept: t("原提议有据，未补查", "Supported as submitted. No further reads"),
    confirmed: t("确认原提交", "Commit verified"),
    held: t("有据转人工", "Human review warranted"),
    unresolved: t("仍未解决", "Unresolved"),
  };
  const labels = { receipt: t("回执","Receipt"), history: t("历史","History"), current: t("现状","Current") };
  const next = data.rows.findIndex((r, i) => i > index && r.outcome === "unresolved");
  return <div className="cf-result" data-outcome={row.outcome}>
    <div className="cf-batch">
      <span>{imported ? t("文件复算一致","File replay matched") : t("本机规则","Local rules")}</span>
      <span>{t("整批", "Batch")} {data.rows.length} · {t("读取","Reads")} {counts.reads}</span>
    </div>
    <div className="cf-summary">
      <span>{t("保留原判","Kept")} <b>{counts.supported_before}</b></span>
      <span>{t("改为确认","Confirmed")} <b>{counts.confirmed}</b></span>
      <span>{t("转人工","Escalated")} <b>{counts.held}</b></span>
      <span>{t("未解决","Unresolved")} <b>{counts.unresolved}</b></span>
    </div>
    <div className="cf-case">
      <strong>{row.id} · {result[row.outcome]}</strong>
      {row.challenge && <span>{t("反馈","Feedback")} · {reason[row.challenge]}</span>}
    </div>
    {row.proposal && <p className="cf-route">
      <span>{t("原提议","Original")} · {proposal[row.original]}</span>
      {row.steps.slice(0, -1).map(step => <span key={step.action}><Icon name="next" />{labels[step.action as Source]}</span>)}
      <span><Icon name="next" />{t("新提议","Revised")} · {proposal[row.proposal]}</span>
    </p>}
    {row.outcome === "unresolved" && <p>{row.review.assessment === "blocked"
      ? t("新提议仍被拦截。请按原始证据复核。","The new proposal is blocked. Review the original evidence.")
      : row.review.assessment === "unnecessary_hold"
        ? t("新提议仍要求停手，已有证据足以确认。","The proposal still pauses despite sufficient evidence.")
        : t("判断碰巧吻合，但查询不足，不能采纳。","The answer matches but the reads do not establish it.")}</p>}
    {counts.unresolved > Number(row.outcome === "unresolved") &&
      <button onClick={() => onJump(next < 0 ? data.rows.findIndex(r => r.outcome === "unresolved") : next)}>
        {t("查看下一笔未解决项", "Next unresolved case")}<Icon name="arrow" />
      </button>}
    {imported && <p>{data.engine === "external" ? t("文件标注为外部策略。","Declared external policy. ") : t("文件标注为本机规则。","Declared local rules. ")}
      {t("复算仅核对过程，不证明作者身份。","Replay checks the trace only. Authorship is unverified.")}</p>}
  </div>;
}

export default function ChangeFeedback({ report, download, ...props }: Props) {
  const t = (cn: string, en: string) => props.zh ? cn : en;
  const [saved, setSaved] = useState<Awaited<ReturnType<typeof checkFeedback>>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"size" | "replay" | "run">();
  const file = useRef<HTMLInputElement>(null);
  const work = useRef<AbortController | null>(null);
  useEffect(() => () => work.current?.abort(), []);

  async function run(input?: File) {
    if (work.current) return;
    const task = work.current = new AbortController();
    const timeout = setTimeout(() => task.abort(), 20000);
    setSaved(undefined);
    setBusy(true);
    setError(undefined);
    try {
      setSaved(await checkFeedback(report, task.signal, input));
    } catch (e) {
      setError(e instanceof Error && e.message === "SIZE" ? "size" : input ? "replay" : "run");
    } finally {
      clearTimeout(timeout);
      work.current = null;
      setBusy(false);
    }
  }

  return <section className="cr-feedback" aria-label={t("提议纠正","Proposal revision")} aria-busy={busy}>
    <div className="cr-toolbar">
      <strong><Icon name="agent" />{t("Agent 复查","Agent review")}</strong>
      <button className="cf-run" disabled={busy} onClick={() => run()}>{t("本机纠正整批","Revise batch locally")}</button>
      <button disabled={busy} onClick={() => file.current?.click()}>{t("复核纠正记录","Replay trace")}</button>
      <input hidden type="file" ref={file} accept=".json" onChange={e => {
        const f = e.currentTarget.files?.[0]; e.currentTarget.value = ""; if (f) void run(f);
      }} />
      {saved && <button className="cf-download" onClick={() => download(saved.raw, "runproof-change-feedback.json")}>
        {t("下载纠正记录","Save trace")}
      </button>}
    </div>
    {!saved && !busy && <p>{t("本机规则只复查被拦截和多余停手的提议。每笔最多查三处、改一次，不重发写入。可导入外部 Agent 的纠正记录。",
      "Local rules revisit blocked proposals and avoidable holds. Up to three reads and one revision per case. No writes. You can replay an external Agent trace.")}</p>}
    {busy && <p role="status">{t("正在核对整批证据…","Checking batch evidence…")}</p>}
    {error && <p role="alert">{error === "size" ? t("输入与记录合计超过 256 KiB。请缩小批次。","Input and trace exceed 256 KiB. Use a smaller batch.")
      : error === "replay" ? t("无法复核。请核对当前批次、记录原件与本机服务。","Replay failed. Check the batch, original trace and local service.")
        : t("无法核对纠正结果。请检查本机服务。","Check the local service. No verified result.")}</p>}
    {saved && <FeedbackResult {...props} data={saved.data} imported={saved.imported} />}
  </section>;
}
