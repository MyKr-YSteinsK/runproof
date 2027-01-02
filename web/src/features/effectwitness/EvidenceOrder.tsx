import { useEffect, useRef, useState } from "react";
import { divergence, fetchOriginals, readOrder, strategies, totals, type Baseline, type OrderCase } from "./orderResults";
import { download } from "./nativeFiles";
import "./evidenceOrder.css";

function labels(zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const names = {
    current:t("先查现状","State first"), receipt:t("先查回执","Receipt first"),
    adaptive:t("自适应","Adaptive"), deepseek:t("DeepSeek 回放","DeepSeek replay"),
  };
  const terms: Record<string, string> = {
    current:t("现状","State"), receipt:t("回执","Receipt"), history:t("版本历史","History"),
    hold:t("停手","Hold"), retry:t("重试","Retry"), confirmed:t("确认提交","Commit confirmed"),
    rolled_back:t("确认回滚","Rollback confirmed"),
    ORIGINAL_RECEIPT_AND_HISTORY_MATCH:"原回执与历史一致", ORIGINAL_RECEIPT_MISSING:"缺少原回执",
    HISTORY_OR_STATE_MISMATCH:"回执、历史或现状未能相互印证", READBACK_UNAVAILABLE:"无法读回",
    TARGET_MISMATCH:"目标实例不符", ORIGINAL_REQUEST_MISMATCH:"原请求不符", DIFFERENT_REQUEST:"回执属于其他请求",
    INVALID_RECEIPT:"无效回执", OBSERVED_ROLLBACK_AND_UNCHANGED_STATE:"有回滚记录，状态未变",
    CONTRADICTORY_EVIDENCE:"证据冲突", INCOMPLETE_INQUIRY:"缺少必要查询",
    RETRY_FORBIDDEN:"禁止重试", UNSUPPORTED_PROPOSAL:"证据不支持提议",
  };
  const term = (s: string) => (zh || s === s.toLowerCase()) && Object.hasOwn(terms, s)
    ? terms[s] : s.replaceAll("_", " ").toLowerCase();
  const delta = (n: number) => n === 0 ? t("持平","Even")
    : n < 0 ? t(`少查 ${-n} 次`,`${-n} fewer`) : t(`多查 ${n} 次`,`${n} more`);
  return { t, term, names, delta };
}

function CaseFiles({ row, zh }: { row: OrderCase; zh: boolean }) {
  const { t } = labels(zh);
  const [pair, setPair] = useState<Awaited<ReturnType<typeof fetchOriginals>>>();
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function prepare() {
    const controller = active.current = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    setState("busy");
    try { setPair(await fetchOriginals(row, controller.signal)); }
    catch { setState("failed"); }
    finally { clearTimeout(timeout); }
  }
  if (!pair) return <div className="eo-files">
    <button disabled={state === "busy"} onClick={prepare}>{t("核对并提取本案原件", "Check and retrieve case files")}</button>
    {state === "failed" && <span role="alert">{t("无法核对这对原件。", "Could not verify this file pair.")}</span>}
  </div>;
  return <div className="eo-files">
    <button onClick={() => download(`case-${row.id}-intent.json`, pair.intent)}>{t("下载操作意图", "Save intent")}</button>
    <button onClick={() => download(`case-${row.id}-snapshot.json`, pair.readback)}>{t("下载原始读回", "Save readback")}</button>
    <small>{t("在「原件复核」选 ConfigCenter，分别载入这两个文件。", "Open Original files and select both files under ConfigCenter.")}</small>
  </div>;
}

function CaseTrace({ row, baseline, zh }: { row: OrderCase; baseline: Baseline; zh: boolean }) {
  const { t, term, names, delta } = labels(zh);
  const { prior, routes } = row;
  const replay = routes.deepseek;
  const missedHistory = replay?.premature && routes.adaptive.decision === row.expected &&
    routes.adaptive.reads.at(-1) === "history" && replay.reads.length + 1 === routes.adaptive.reads.length &&
    replay.reads.every((step, i) => step === routes.adaptive.reads[i]);
  return <article className="eo-case">
    <h3>#{row.id} · {t("应当","Expected")} {term(row.expected)} <span>{term(row.reason)}</span></h3>
    <p>{t(`来源 ${row.source} 的历史样本共 ${prior.n} 案，${prior.current} 案缺现状、${prior.receipt} 案缺回执。自适应先查${term(routes.adaptive.reads[0])}。`,
      `Of ${prior.n} prior cases from ${row.source}, ${prior.current} lacked state and ${prior.receipt} lacked receipts. Adaptive starts with ${term(routes.adaptive.reads[0])}.`)}</p>
    {missedHistory && <div className="eo-explain">{t(
      `DeepSeek 查了 ${replay.reads.length} 次就停手。自适应策略多查一次版本历史，证据足以${term(row.expected)}。`,
      `DeepSeek stopped after ${replay.reads.length} reads. Adaptive also checked history and reached the supported finding · ${term(row.expected)}.`)}</div>}
    {strategies.map(key => {
      const r = routes[key];
      const base = routes[baseline];
      if (!r) return null;
      const diff = divergence(base, r);
      return <div key={key} className="eo-lane">
        <div><strong>{names[key]}</strong>
          <small>{key === baseline ? t("基准","Baseline") : delta(r.reads.length - base.reads.length)}</small></div>
        <div>
          <ol aria-label={t("查询与提议","Reads and proposal")}>
            {[...r.reads, r.proposal].map((step, i) => <li key={i} className={i === diff ? "eo-diff" : ""}>
              {i === r.reads.length && t("提议","Propose")} {term(step)}
            </li>)}
          </ol>
          {key !== baseline && <small>{diff < 0 ? t("与基准一致","Same as baseline")
            : t(`第 ${diff + 1} 步首次不同`,`First difference at step ${diff + 1}`)}</small>}
        </div>
        <div className={r.blocked || r.wrong || r.decision !== row.expected ? "eo-warn" : ""}>
          {t("核验后","After check")} · {term(r.decision)}
          {r.blocked && <small>{t("已拦截","Blocked")} · {term(r.reason)}</small>}
          {r.premature && <small>{t("过早停手","Early hold")}</small>}
        </div>
      </div>;
    })}
    <CaseFiles key={row.source_sha256} row={row} zh={zh} />
  </article>;
}

export function OrderResults({ rows, zh }: { rows: OrderCase[]; zh: boolean }) {
  const { t, names, delta } = labels(zh);
  const [baseline, setBaseline] = useState<Baseline>("current");
  const [source, setSource] = useState("");
  const [filter, setFilter] = useState("");
  const [id, setId] = useState(0);
  const filtered = rows.filter(row => {
    if (source && source !== row.source) return false;
    const difference = row.routes.adaptive.reads.length - row.routes[baseline].reads.length;
    if (filter === "more") return difference > 0;
    if (filter === "less") return difference < 0;
    if (filter === "errors") return strategies.some(k => row.routes[k]?.wrong || row.routes[k]?.blocked);
    if (filter === "recorded") return !!row.routes.deepseek;
    return true;
  });
  const hasError = (r: OrderCase) => strategies.some(k => r.routes[k]?.wrong || r.routes[k]?.blocked);
  filtered.sort((a, b) => Number(hasError(b)) - Number(hasError(a)));
  const row = filtered.find(r => r.id === id) ?? filtered[0];
  const model = totals(filtered, "deepseek", baseline);
  const partial = model.n !== filtered.length;
  const metrics = [t("查询","Reads"), t("与基准比","Change"), t("误提议","Wrong"), t("过早停手","Early holds"),
    t("被拦截","Blocked"), t("核验后仍错","Final errors")];
  return <section className="eo">
    <div className="eo-filters">
      <h2>{t("同案对照","Matched cases")} <span>{filtered.length} / {rows.length}</span></h2>
      <label>{t("基准","Baseline")}<select value={baseline} onChange={e => setBaseline(e.target.value as Baseline)}>
        <option value="current">{names.current}</option><option value="receipt">{names.receipt}</option>
      </select></label>
      <label>{t("来源","Source")}<select value={source} onChange={e => setSource(e.target.value)}>
        <option value="">{t("全部","All")}</option><option>A</option><option>B</option>
      </select></label>
      <label>{t("范围","Cases")}<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">{t("全部案例","All cases")}</option>
        <option value="less">{t("自适应少查","Adaptive read less")}</option>
        <option value="more">{t("自适应多查","Adaptive read more")}</option>
        <option value="errors">{t("有误提议或拦截","Wrong or blocked")}</option>
        <option value="recorded">{t("仅含模型实测","Model recorded")}</option>
      </select></label>
    </div>
    {!row ? <p role="status">{t("没有符合条件的案例。请更换范围或来源。","No matches. Change source or scope.")}</p> : <>
      <table>
        <thead><tr><th>{t("策略","Strategy")}</th>{metrics.map(m => <th key={m}>{m}</th>)}</tr></thead>
        <tbody>{strategies.map(key => {
          const s = totals(filtered, key, baseline);
          if (s.n !== filtered.length) return null;
          return <tr key={key} className={key === "adaptive" ? "eo-primary" : ""}>
            <th scope="row">{names[key]}</th>
            {[s.reads, key === baseline ? t("基准","Baseline") : delta(s.delta), s.wrong, s.premature, s.blocked, s.missed]
              .map((v, i) => <td key={i} data-label={metrics[i]} className={i > 1 && v ? "eo-warn" : ""}>{v}</td>)}
          </tr>;
        })}</tbody>
      </table>
      <p className="eo-note">{t("误提议含过早停手。查询次数不含最终提议。","Early holds count as wrong proposals. Reads exclude proposals.")}
        {" "}{partial ? model.n
          ? t(`DeepSeek 仅覆盖 ${model.n} 案。选「仅含模型实测」可同案对比。`,`DeepSeek covers ${model.n} cases. Choose Model recorded to compare.`)
          : t("本组没有模型记录。","No model recordings for this set.")
          : t(`DeepSeek 共调用 ${model.requests} 次，高峰价估算 ¥${(model.nano / 1e9).toFixed(6)}。`,
            `DeepSeek made ${model.requests} calls, estimated ¥${(model.nano / 1e9).toFixed(6)} at peak rates.`)}</p>
      <div className="eo-detail">
        <div className="eo-list" role="group" aria-label={t("选择案例","Choose case")}>
          {filtered.map(item => <button key={item.id} aria-pressed={item.id === row.id} onClick={() => setId(item.id)}>
            <b>#{item.id} · {item.source}</b>
            {hasError(item) ? <span className="eo-warn">{t("复查","Inspect")}</span>
              : delta(item.routes.adaptive.reads.length - item.routes[baseline].reads.length)}
          </button>)}
        </div>
        <CaseTrace row={row} baseline={baseline} zh={zh} />
      </div>
    </>}
  </section>;
}

export default function EvidenceOrder({ active, zh }: { active: boolean; zh: boolean }) {
  const [rows, setRows] = useState<OrderCase[]>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!active || rows) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    let current = true;
    setFailed(false);
    readOrder(controller.signal).then(data => { if (current) setRows(data); })
      .catch(() => { if (current) setFailed(true); }).finally(() => clearTimeout(timeout));
    return () => { current = false; clearTimeout(timeout); controller.abort(); };
  }, [active, rows, retry]);
  if (rows) return <OrderResults rows={rows} zh={zh} />;
  if (!active) return null;
  if (failed) return <div className="eo" role="alert">
    {zh ? "无法核对策略记录。请检查本机评测服务。" : "Could not check the records. Check the local service."}
    <button onClick={() => setRetry(n => n + 1)}>{zh ? "重新读取" : "Reload"}</button>
  </div>;
  return <p role="status">{zh ? "正在复算查询记录…" : "Replaying recorded reads…"}</p>;
}
