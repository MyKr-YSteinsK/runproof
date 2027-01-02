import { useEffect, useState } from "react";
import { sha256Hex } from "../../app/browserChecks";
import { Icon } from "../../components/RunProofIcon";
import { canonicalChange, postChange, validateChange, type ChangeCase, type ChangeInput, type Finding } from "./changeReviewApi";
import "./feedbackTrial.css";

const arms = ["blind", "guided"] as const;
const reads = ["receipt", "history", "current"] as const;
type Arm = typeof arms[number];
type Read = typeof reads[number];
type Proposal = "confirm" | "hold" | "retry";
type Step = {
  action: Read | Proposal | "invalid"; result: unknown; input_sha256: string;
  meter: { wire_sha256: string; usage: { prompt_tokens: number; completion_tokens: number } };
};
type Route = {
  proposal: Proposal | null; outcome: "confirmed" | "held" | "unresolved" | "invalid";
  grounded: boolean; review: Finding; steps: Step[]; missing: Read[];
};
type Row = Record<Arm, Route> & { id: string; original: ChangeCase["proposal"]; challenge: Read | "retry" | "hold" };
type Counts = Record<Route["outcome"] | "reads" | "calls" | "retries", number>;
type Trial = {
  input: ChangeInput; input_sha256: string; rows: Row[]; summary: Record<Arm, Counts>;
  engine: string; schema: string; new_provider_requests: number; writes_authorized: false;
};

const hash = (text: string) => sha256Hex(new TextEncoder().encode(text));
const pin = (s: string) => typeof s === "string" && /^[0-9a-f]{64}$/.test(s);

// The local verifier replays the experiment. Bind both columns and their displayed totals to that response.
export async function parseTrial(raw: string) {
  const data: Trial = JSON.parse(raw);
  if (data?.schema !== "runproof.feedback-trial.v1" || data.engine !== "openjiuwen/deepseek-flash" ||
      data.new_provider_requests !== 0 || data.writes_authorized !== false || raw !== canonicalChange(data) ||
      !Array.isArray(data.rows) || data.rows.length !== 12) throw Error("INVALID");
  const requests = new Set<string>();
  for (const arm of arms) {
    await validateChange({ ...data, schema: "runproof.change-report.v1", rows: data.rows.map(row => row[arm].review) });
    const total: Counts = { reads:0, calls:0, retries:0, confirmed:0, held:0, unresolved:0, invalid:0 };
    for (const [i, row] of data.rows.entries()) {
      const item = data.input.cases[i], route = row[arm];
      const { steps, proposal, grounded, outcome, review, missing = [] } = route;
      const invalid = outcome === "invalid";
      const expected = proposal === null ? "invalid" : !grounded ? "unresolved" : proposal === "hold" ? "held" : "confirmed";
      if (item.id !== row.id || row.original !== item.proposal || ![...reads,"retry","hold"].includes(row.challenge) ||
          !Array.isArray(steps) || !steps.length || steps.length > 4 || steps.at(-1)?.action !== (proposal ?? "invalid") ||
          (invalid ? grounded || canonicalChange(steps.at(-1)?.result) !== '{"error":"CALL_REQUIRED"}'
            : !proposal || !["confirm","hold","retry"].includes(proposal) || !Array.isArray(route.missing)) ||
          typeof grounded !== "boolean" || outcome !== expected ||
          (grounded && (review.assessment !== "supported" || proposal === "retry" || (proposal === "confirm" && steps.length !== 4))) ||
          new Set(steps.map(step => step.action)).size !== steps.length ||
          steps.slice(0,-1).some(step => !reads.includes(step.action as Read)) ||
          !Array.isArray(missing) || new Set(missing).size !== missing.length || (grounded && missing.length > 0) ||
          missing.some(k => !reads.includes(k) || steps.some(s => s.action === k)) ||
          canonicalChange({ ...review, assessment:null }) !== canonicalChange({ ...row.blind.review, assessment:null })) {
        throw Error("INVALID");
      }
      for (const step of steps) {
        const { usage, wire_sha256 } = step.meter;
        if (!pin(step.input_sha256) || !pin(wire_sha256) || requests.has(wire_sha256) ||
            ![usage.prompt_tokens, usage.completion_tokens].every(n => Number.isSafeInteger(n) && n >= 0)) throw Error("INVALID");
        requests.add(wire_sha256);
      }
      total[outcome]++;
      total.reads += steps.length - 1;
      total.calls += steps.length;
      total.retries += Number(proposal === "retry");
    }
    if (Object.keys(total).some(k => total[k as keyof Counts] !== data.summary[arm][k as keyof Counts])) throw Error("INVALID");
  }
  return { data, raw, sha256:await hash(raw) };
}

export async function loadTrial(signal: AbortSignal) {
  const raw = await postChange(JSON.stringify({ trial: "feedback" }), signal);
  const result = await parseTrial(raw);
  if (result.sha256 !== "7f66a4f58a003adde4bc47c8e20eaf0505d59aa6c1833782cbe22fb358c5812a") throw Error("INVALID");
  signal.throwIfAborted();
  return result;
}

type Saved = Awaited<ReturnType<typeof loadTrial>>;
function download(raw: string) {
  const url = URL.createObjectURL(new Blob([raw], { type:"application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "runproof-feedback-trial.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function divergence(row: Row) {
  return row.blind.steps.findIndex((step, i) => row.guided.steps[i]?.action !== step.action);
}

const paired = (row: Row) => row.blind.outcome !== "invalid" && row.guided.outcome !== "invalid";

function labels(zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const armName = { blind:t("无提示", "No hint"), guided:t("有提示", "With hint") };
  const action = {
    receipt:t("查回执","Read receipt"), history:t("查历史","Read history"), current:t("查现状","Read current"),
    active:t("确认提交且现值一致","Confirm commit and current match"), confirm:t("确认提交","Confirm commit"),
    hold:t("停手核对","Hold"), retry:t("建议重发","Propose retry"),
    invalid:t("未按要求调用工具","Invalid tool response"),
  };
  const verdict = { confirmed:t("确认有据","Verified commit"), held:t("有据转人工","Review warranted"),
    unresolved:t("未解决","Unresolved"), invalid:t("无效回复","Invalid response") };
  const hint = {
    receipt:t("核对原请求的回执","Check the original receipt"), history:t("核对原版本和写入值","Check revision history"),
    current:t("核对当前状态","Check current state"), retry:t("原提议要求重发，不能执行","Original retry proposal. Execution forbidden"),
    hold:t("核对是否需要停手","Check whether to hold"),
  };
  const reasons: Record<string, string> = {
    MISSING_RECEIPT:t("缺少原回执","No matching receipt"),
    RECEIPT_MISMATCH:t("回执与原请求不符","Receipt mismatch"),
    MISSING_HISTORY:t("缺少原版本记录","Missing history"),
    AMBIGUOUS_HISTORY:t("历史记录不唯一","Multiple historical records"),
    HISTORY_MISMATCH:t("历史与原请求不符","Historical identity mismatch"),
    VALUE_MISMATCH:t("原版本与写入目标不符","Historical values differ"),
    NO_CURRENT:t("缺少当前读回","No current record"),
    WRONG_TARGET:t("读回对象错误","Wrong target"),
    STALE_CURRENT:t("读回版本过早","Stale readback"),
    MISSING_FIELDS:t("读回缺少字段","Missing fields"),
    CONFLICT:t("同一版本出现矛盾","Conflicting records at one revision"),
  };
  const difference = (row: Row) => {
    if (!paired(row)) return t("无效回复","Invalid response");
    const delta = row.guided.steps.length - row.blind.steps.length;
    if (row.guided.grounded !== row.blind.grounded) return row.guided.grounded ? t("补足依据","Resolved") : t("失去依据","Regression");
    if (!row.guided.grounded) return t("均未解决","Both unresolved");
    if (delta) return delta > 0 ? t("多查 " + delta + " 次", "+" + delta + " reads") : t("少查 " + -delta + " 次", "−" + -delta + " reads");
    return divergence(row) < 0 ? t("相同","Same") : t("选择不同","Different");
  };
  return { t, armName, action, hint, verdict, difference, reasons };
}

function readback(item: ChangeCase, source: Step["action"], zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  if (!reads.includes(source as Read)) return "";
  if (source === "history" && item.history && item.history.length !== 1) {
    return item.history.length + t(" 条记录", " records");
  }
  const record = source === "history" ? item.history?.[0] : source === "receipt" ? item.receipt : item.current;
  if (!record) return t("未取得", "Missing");
  if (record.target !== item.target) return t("对象不符", "Wrong target");
  if ("request" in record && record.request !== item.request) return t("请求号不符", "Wrong request");
  const rev = "v" + record.version;
  if (!("values" in record)) return rev;
  const same = Object.entries(item.expected).every(([k,v]) => v === record.values[k]);
  return rev + " · " + (same ? t("值一致","Values match") : t("值不符","Values differ"));
}

function Lane({ arm, row, item, zh }: { arm: Arm; row: Row; item: ChangeCase; zh: boolean }) {
  const { armName, action, t, verdict } = labels(zh);
  const { steps, review, outcome, missing, proposal } = row[arm];
  const tokens = steps.reduce((sum, {meter}) => sum + meter.usage.prompt_tokens + meter.usage.completion_tokens, 0);
  return <section className="ft-lane" data-arm={arm}>
    <h4>{armName[arm]}<small>{steps.length - 1} {t("次查询","reads")}</small></h4>
    <ol>{steps.map((s,i) => <li key={i} className={divergence(row) === i ? "ft-first" : undefined}>
      <span>{i+1}</span>{action[s.action]}
      {i < steps.length - 1 && <small>{readback(item, s.action, zh)}</small>}
    </li>)}</ol>
    <strong data-outcome={outcome}>{verdict[outcome]}</strong>
    {outcome === "invalid" && <p>{t("没有形成提议，已计量。单列，不计作误判。","Metered without a proposal. Excluded from decision errors.")}</p>}
    {outcome === "unresolved" && <p>
      {proposal === "retry" ? t("重发提议已拦截，未执行","Retry blocked and never executed")
        : review.assessment === "blocked" ? t("提议被拦截","Proposal blocked")
        : review.assessment === "unnecessary_hold" ? t("证据足够却停手","Unnecessary hold")
        : t("结论吻合，取证不足","Right answer, missing proof")}
      <br />{missing.length ? t("尚需","Still needed") + " · " + missing.map(key => action[key]).join(" / ")
        : steps.length === 1 ? t("未查询任何证据","No evidence read")
          : t("查过关键证据，仍然误判","Misjudged after checking the key evidence")}
    </p>}
    <small>{steps.length} {t("次模型调用","calls")} · {tokens} tokens</small>
  </section>;
}

function Evidence({ item, review, zh }: { item: ChangeCase; review: Finding; zh: boolean }) {
  const { t } = labels(zh);
  const value = (row: ChangeCase["receipt"]) => row
    ? [row.request, row.target, "v" + row.version].join(" · ") : t("缺失","Missing");
  return <details className="ft-evidence">
    <summary>{t("查看原始证据","Inspect source evidence")}</summary>
    <dl>
      <dt>{t("请求","Request")}</dt><dd>{value(item)} · {JSON.stringify(item.expected)}</dd>
      <dt>{t("回执","Receipt")}</dt><dd>{value(item.receipt)}</dd>
      <dt>{t("历史","History")}</dt><dd>{item.history?.length ? item.history.map((h,i) =>
        <div key={i}>{value(h)} · {JSON.stringify(h.values)}</div>) : t("缺失","Missing")}</dd>
      <dt>{t("现状","Current")}</dt><dd>{item.current
        ? item.current.target + " · v" + item.current.version + " · " + JSON.stringify(item.current.values) : t("缺失","Missing")}</dd>
      <dt>{t("核验码","Check")}</dt><dd>{review.reason}</dd>
    </dl>
  </details>;
}

type Replay = { onReplay?: (source: ChangeCase) => void };
export function TrialResults({ saved, zh, onReplay }: { saved: Saved; zh: boolean } & Replay) {
  const { t, armName, action, difference, hint, reasons } = labels(zh);
  const { data, raw, sha256 } = saved;
  const { rows, summary } = data;
  const complete = rows.filter(paired);
  const supported = (arm: Arm) => complete.filter(r => r[arm].grounded).length;
  const readsUsed = (arm: Arm) => complete.reduce((total, r) => total + r[arm].steps.length - 1, 0);
  const better = complete.filter(r => !r.blind.grounded && r.guided.grounded).length;
  const worse = complete.filter(r => r.blind.grounded && !r.guided.grounded).length;
  const [index, setIndex] = useState(() => {
    const preferred = complete.find(r => !r.blind.grounded && r.guided.grounded)
      ?? complete.find(r => r.blind.grounded && !r.guided.grounded)
      ?? complete.find(r => r.blind.steps.length !== r.guided.steps.length)
      ?? complete.find(r => divergence(r) >= 0);
    return preferred ? rows.indexOf(preferred) : 0;
  });
  const row = rows[index], item = data.input.cases[index];
  const first = divergence(row);
  const review = row.blind.review;
  const metrics: Record<keyof Counts, string> = {
    confirmed:t("确认提交","Confirmed"), held:t("转人工","Escalated"), unresolved:t("未解决","Unresolved"), invalid:t("无效回复","Invalid"),
    reads:t("查询","Reads"), calls:t("模型调用","Calls"), retries:t("提议重发","Retry proposals"),
  };
  return <section className="ft-trial">
    <div className="ft-head">
      <h2>DeepSeek Flash <small>· openJiuwen · {t("完整配对","Complete pairs")} {complete.length} / {rows.length}</small></h2>
      <button className="ft-download" onClick={() => download(raw)}><Icon name="file" />{t("下载整组记录","Download full record")}</button>
    </div>
    <p className="ft-paired">
      <strong>{t("完整配对 · 无提示 → 有提示","Complete pairs · No hint → With hint")}</strong>
      <span>{t("有据判断","Supported")} {supported("blind")} → {supported("guided")}</span>
      <span>{t("查询","Reads")} {readsUsed("blind")} → {readsUsed("guided")}</span>
      <span>{better} {t("笔改善，","improved, ")}{worse} {t("笔退步","regressed")}</span>
    </p>
    <table className="ft-summary">
      <thead><tr><th>{t("初审提示","Hint")}</th>{Object.entries(metrics).map(([key,name]) => <th key={key}>{name}</th>)}</tr></thead>
      <tbody>{arms.map(arm => <tr key={arm}>
        <th scope="row">{armName[arm]}</th>
        {(Object.keys(metrics) as (keyof Counts)[]).map(k => <td key={k} data-metric={metrics[k]}>{summary[arm][k]}</td>)}
      </tr>)}</tbody>
    </table>
    <p className="ft-note">{t("上表统计全部调用，无效回复单列，不参与配对比较。转人工表示查到了问题，不能据此确认写入。",
      "Totals include all calls. Invalid responses are excluded from paired comparisons. Escalation leaves the write unconfirmed.")}</p>
    <div className="ft-layout">
      <div role="group" aria-label={t("选择变更","Select change")} className="ft-list">
        {rows.map((r,i) => <button key={r.id} data-index={i} onClick={() => setIndex(i)} aria-pressed={i === index}>
          <b>{String(i+1).padStart(2,"0")} · {data.input.cases[i].system}</b><small>{difference(r)}</small>
        </button>)}
      </div>
      <select className="ft-picker" aria-label={t("选择变更","Select change")} value={index} onChange={e => setIndex(Number(e.target.value))}>
        {rows.map((r,i) => <option key={r.id} value={i}>{i+1} · {data.input.cases[i].system} · {difference(r)}</option>)}
      </select>
      <article className="ft-case" key={row.id}>
        <h3>{item.system} · {row.id}<span>{!paired(row) ? t("不计入配对比较","Excluded from pairs") : first < 0 ? t("两次选择相同","Identical choices")
          : t("第 " + (first+1) + " 步开始不同","First difference at step " + (first+1))}</span></h3>
        <p>{t("上游原提议","Upstream proposal")} · <b>{action[row.original]}</b></p>
        {onReplay && <button className="ft-download ft-replay" onClick={() => onReplay(item)}>{t("用这笔原案建回归组","Build a suite from this case")}</button>}
        <p>{t("仅提示组看到","Hint shown in one run")} · <code>{row.challenge}</code> · {hint[row.challenge]}</p>
        <div className="ft-lanes">{arms.map(arm => <Lane key={arm} arm={arm} row={row} item={item} zh={zh} />)}</div>
        <div className="ft-check"><Icon name="check" />
          {t("独立核验","Independent check")} · {review.committed ? t("原提交有据","Commit verified")
            : t("原提交未证实","Commit unverified") + " (" + (reasons[review.reason] ?? review.reason) + ")"}
          {" · "}{review.current === "unknown" ? t("现值无法判断","Current state unknown")
          : review.current === "same" ? t("现值一致","Current values match")
          : t("现值有差异","Values differ") + " (" + review.changed.join(", ") + ")"}
        </div>
        <Evidence item={item} review={review} zh={zh} />
      </article>
    </div>
    <div className="ft-fingerprint">SHA-256 <code>{sha256}</code></div>
  </section>;
}

export default function FeedbackTrial({ active, zh, onReplay }: { active: boolean; zh: boolean } & Replay) {
  const [saved, setSaved] = useState<Saved>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!active || saved) return;
    const task = new AbortController();
    let mounted = true;
    const timer = setTimeout(() => task.abort(), 20000);
    setFailed(false);
    loadTrial(task.signal).then(value => { if (mounted) setSaved(value); })
      .catch(() => { if (mounted) setFailed(true); }).finally(() => clearTimeout(timer));
    return () => { mounted = false; clearTimeout(timer); task.abort(); };
  }, [active, saved, retry]);
  if (saved) return <TrialResults saved={saved} zh={zh} onReplay={onReplay} />;
  if (!active) return null;
  if (failed) return <div className="ft-trial" role="alert">
    {zh ? "无法复算两组记录。请检查本机评测服务。" : "Could not replay both records. Check the local service."}
    <button onClick={() => setRetry(n => n + 1)}>{zh ? "重新读取" : "Reload"}</button>
  </div>;
  return <p role="status">{zh ? "正在复算两组模型记录…" : "Replaying both model traces…"}</p>;
}
